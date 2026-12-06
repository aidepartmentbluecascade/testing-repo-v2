"""
NeuralHire — Interview Session Service
Voice-first interview flow with OpenAI grading, FER, and SER.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from statistics import mean
from typing import Any
import base64
import json
import os
import tempfile

from openai import OpenAI

from ..config import settings
from ..database import get_db
from ..services.rag_service import get_cv_context_for_interviewee

MAX_QUESTIONS = 5
_openai_client: OpenAI | None = None
_executor = ThreadPoolExecutor(max_workers=4)
_ser_model = None
_ASSETS_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "playback_assets")


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _slug_ts(ts: str) -> str:
    return (ts or datetime.utcnow().isoformat()).replace(":", "-").replace(".", "-")


def _write_face_asset(interviewee_id: str, frame_b64: str, ts: str) -> str | None:
    try:
        raw = frame_b64.split(",", 1)[1] if "," in frame_b64 else frame_b64
        img_data = base64.b64decode(raw)
        rel_dir = os.path.join("playback_assets", interviewee_id, "face")
        abs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", rel_dir.replace("/", os.sep))
        _ensure_dir(abs_dir)
        filename = f"face_{_slug_ts(ts)}.jpg"
        abs_path = os.path.join(abs_dir, filename)
        with open(abs_path, "wb") as f:
            f.write(img_data)
        return f"/static/{rel_dir}/{filename}".replace("\\", "/")
    except Exception:
        return None


def _write_voice_assets(interviewee_id: str, question_index: int, audio_bytes: bytes, ts: str, emotion: str, confidence: float, arousal: float) -> tuple[str | None, str | None]:
    try:
        rel_dir = os.path.join("playback_assets", interviewee_id, "voice")
        abs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", rel_dir.replace("/", os.sep))
        _ensure_dir(abs_dir)
        stem = f"q{int(question_index)}_{_slug_ts(ts)}"
        audio_name = f"{stem}.webm"
        svg_name = f"{stem}.svg"

        audio_abs = os.path.join(abs_dir, audio_name)
        with open(audio_abs, "wb") as f:
            f.write(audio_bytes)

        conf_pct = max(0.0, min(100.0, float(confidence) * 100.0))
        arousal_pct = max(0.0, min(100.0, float(arousal) * 100.0))
        bars = []
        for i in range(24):
            base = 16 + ((i * 11) % 52)
            mod = int((conf_pct * 0.28) + (arousal_pct * 0.22))
            h = max(8, min(84, base + mod - (i % 5) * 3))
            x = 10 + i * 8
            y = 96 - h
            bars.append(f'<rect x="{x}" y="{y}" width="5" height="{h}" rx="2" fill="rgba(79,195,247,0.72)" />')
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="110" viewBox="0 0 220 110">'
            '<rect x="0" y="0" width="220" height="110" rx="10" fill="rgba(10,10,15,0.94)" />'
            '<text x="10" y="18" fill="rgba(245,245,247,0.92)" font-family="DM Sans, sans-serif" font-size="11">'
            f'Voice Signal • {emotion} • conf {conf_pct:.1f}% • arousal {arousal_pct:.1f}%'
            '</text>'
            + "".join(bars)
            + "</svg>"
        )
        svg_abs = os.path.join(abs_dir, svg_name)
        with open(svg_abs, "w", encoding="utf-8") as f:
            f.write(svg)

        audio_url = f"/static/{rel_dir}/{audio_name}".replace("\\", "/")
        image_url = f"/static/{rel_dir}/{svg_name}".replace("\\", "/")
        return audio_url, image_url
    except Exception:
        return None, None


async def get_interviewee_by_token(token: str) -> dict | None:
    db = get_db()
    return await db.interviewees.find_one({"interview_token": token})


def _get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is missing for interview grading.")
        _openai_client = OpenAI(api_key=settings.openai_api_key)
    return _openai_client


def _get_ser_model():
    global _ser_model
    if _ser_model is None:
        from speechbrain.inference.interfaces import foreign_class
        _ser_model = foreign_class(
            source="speechbrain/emotion-recognition-wav2vec2-IEMOCAP",
            pymodule_file="custom_interface.py",
            classname="CustomEncoderWav2vec2Classifier",
        )
    return _ser_model


def _seed_questions(doc: dict) -> list[str]:
    role = doc.get("additional_info") or "this role"
    return [
        f"Please introduce yourself and explain why you are interested in {role}.",
        "Tell me about one project from your CV that you are most proud of.",
        "What was a difficult technical challenge you faced, and how did you solve it?",
        "How do you work in a team when deadlines are tight?",
        f"Why should we select you for {role}?",
    ]


def _build_context_block(chunks: list[str]) -> str:
    if not chunks:
        return "No CV context found."
    return "\n\n".join(f"- {c[:500]}" for c in chunks[:10])


def _safe_json(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except Exception:
            return {}
    return {}


def _is_transcript_usable(text: str) -> tuple[bool, str]:
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "No speech detected clearly."
    words = [w for w in cleaned.split() if w.strip()]
    if len(words) < 3:
        return False, "Answer is too short or unclear."

    alpha_chars = sum(1 for c in cleaned if c.isalpha())
    total_chars = max(1, len(cleaned))
    alpha_ratio = alpha_chars / total_chars
    if alpha_ratio < 0.55:
        return False, "Background noise is too high."

    unique_words = len(set(w.lower() for w in words))
    diversity = unique_words / max(1, len(words))
    if len(words) >= 6 and diversity < 0.35:
        return False, "Speech was repetitive or not clear enough."

    return True, ""


def _grade_answer_and_generate_next(
    *,
    role: str,
    cv_chunks: list[str],
    current_question: str,
    transcript: str,
) -> dict[str, Any]:
    client = _get_openai_client()
    prompt = (
        "You are a strict interview grader.\n"
        "Use CV context and candidate transcript.\n"
        "Return strict JSON only with keys:\n"
        "{"
        '"knowledge_score": <0-100 int>, '
        '"reasoning": "<short reason>", '
        '"next_question": "<follow-up based on weak areas and cv>"'
        "}\n\n"
        f"Role: {role}\n\n"
        f"Current question:\n{current_question}\n\n"
        f"Candidate transcript:\n{transcript}\n\n"
        f"CV context:\n{_build_context_block(cv_chunks)}\n"
    )
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "Return only valid compact JSON."},
            {"role": "user", "content": prompt},
        ],
    )
    content = (resp.choices[0].message.content if resp.choices else "") or ""
    parsed = _safe_json(content)
    score = int(parsed.get("knowledge_score", 60))
    score = max(0, min(100, score))
    reasoning = str(parsed.get("reasoning") or "Reasoning unavailable.")[:800]
    next_question = str(parsed.get("next_question") or "Can you share one concrete example from your CV?")[:280]
    return {"knowledge_score": score, "reasoning": reasoning, "next_question": next_question}


def _analyze_face_emotion(frame_b64: str) -> dict[str, Any] | None:
    try:
        import cv2
        import numpy as np
        from deepface import DeepFace
        raw_frame = frame_b64
        if "," in frame_b64:
            frame_b64 = frame_b64.split(",", 1)[1]
        img_data = base64.b64decode(frame_b64)
        arr = np.frombuffer(img_data, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            return None
        result = DeepFace.analyze(frame, actions=["emotion"], enforce_detection=False, detector_backend="opencv")
        item = result[0] if isinstance(result, list) else result
        now = datetime.utcnow()
        capture_sample = (now.second % 5 == 0) and (now.microsecond < 300000)
        return {
            "timestamp": now.isoformat(),
            "dominant_emotion": item.get("dominant_emotion", "neutral"),
            "emotion_scores": item.get("emotion", {}),
            "image": raw_frame if capture_sample else None,
        }
    except Exception:
        return None


def _to_bson_safe(value: Any) -> Any:
    """
    Convert numpy scalars/containers to plain Python types for MongoDB.
    """
    if isinstance(value, dict):
        return {str(k): _to_bson_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_bson_safe(v) for v in value]
    if isinstance(value, tuple):
        return [_to_bson_safe(v) for v in value]
    try:
        import numpy as np
        if isinstance(value, np.generic):
            return value.item()
    except Exception:
        pass
    return value


def _analyze_voice_emotion(audio_bytes: bytes) -> dict[str, Any]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as f:
            f.write(audio_bytes)
            tmp_path = f.name
        model = _get_ser_model()
        out_prob, score, idx, text_lab = model.classify_file(tmp_path)
        label = str(text_lab[0]) if text_lab else "neutral"
        confidence = float(score[0]) if hasattr(score, "__len__") else float(score)
        stress_markers = {"angry", "frustrated", "fear", "sad"}
        arousal_proxy = min(1.0, max(0.0, confidence if label.lower() in stress_markers else 1.0 - confidence))
        return {"predicted_emotion": label, "confidence": confidence, "arousal_proxy": arousal_proxy}
    except Exception:
        return {"predicted_emotion": "neutral", "confidence": 0.0, "arousal_proxy": 0.5}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _compute_face_engagement(frames: list[dict[str, Any]]) -> int:
    if not frames:
        return 50
    negative = {"sad", "angry", "fear", "disgust"}
    positive = {"happy", "surprise", "neutral"}
    pos = sum(1 for f in frames if str(f.get("dominant_emotion", "")).lower() in positive)
    neg = sum(1 for f in frames if str(f.get("dominant_emotion", "")).lower() in negative)
    score = ((pos - neg) / max(1, len(frames)) + 1.0) * 50.0
    return max(0, min(100, round(score)))


def _compute_voice_emotion_score(results: list[dict[str, Any]]) -> int:
    if not results:
        return 50
    arousal = [float(r.get("arousal_proxy", 0.5)) for r in results]
    stability = 1.0 - min(1.0, (max(arousal) - min(arousal)))
    stress_penalty = mean(arousal)
    score = (stability * 70.0) + ((1.0 - stress_penalty) * 30.0)
    return max(0, min(100, round(score)))


def _emotion_distribution(frames: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in frames:
        emo = str(f.get("dominant_emotion", "unknown")).lower()
        out[emo] = out.get(emo, 0) + 1
    return out


def _voice_distribution(results: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in results:
        emo = str(r.get("predicted_emotion", "unknown")).lower()
        out[emo] = out.get(emo, 0) + 1
    return out


async def start_interview_session(token: str) -> dict[str, Any]:
    db = get_db()
    doc = await get_interviewee_by_token(token)
    if not doc:
        raise ValueError("Invalid interview link")
    if doc.get("status") in {"completed", "failed"}:
        raise ValueError("This interview session is no longer active")

    interviewee_id = str(doc["_id"])
    _ensure_dir(_ASSETS_ROOT)
    _ensure_dir(os.path.join(_ASSETS_ROOT, interviewee_id, "face"))
    _ensure_dir(os.path.join(_ASSETS_ROOT, interviewee_id, "voice"))
    try:
        cv_chunks = get_cv_context_for_interviewee(interviewee_id, limit=10)
    except Exception as e:
        print(f"[WARN] CV context unavailable at interview start: {e}")
        cv_chunks = []
    questions = _seed_questions(doc)
    now = datetime.utcnow()
    await db.interviewees.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "status": "in_progress",
                "started_at": now,
                "updated_at": now,
                "session_questions": questions,
                "session_current_index": 0,
                "session_answers": [],
                "session_cv_context": cv_chunks,
                "session_mode": "voice_rag_agent",
                "emotion_data": {"timeline": []},
                "voice_data": {"ser_results": []},
                "proctoring": {
                    "tab_leave_count": 0,
                    "event_count": 0,
                    "events": [],
                    "last_event_at": None,
                    "last_event_type": None,
                },
                # Keep enrolled photo flags; only clear live match samples for this session.
                "face_match.samples": [],
                "face_match.latest_match_pct": None,
                "face_match.verified": None,
                "face_match.avg_match_pct": None,
                "score_report": None,
            }
        },
    )
    # Ensure enrolled flag stays true if photo exists (disk or Mongo backup).
    if doc.get("photo_path") or doc.get("photo_base64"):
        await db.interviewees.update_one(
            {"_id": doc["_id"]},
            {"$set": {"face_match.enrolled": True, "face_match.model": "SFace"}},
        )
    return {
        "candidate_name": doc.get("name"),
        "question_index": 0,
        "question": questions[0],
        "total_questions": MAX_QUESTIONS,
    }


async def record_proctor_event(token: str, event_type: str, detail: str | None = None) -> dict:
    """
    Record browser focus / tab-leave events during an active interview.
    Visible later to recruiters in the interview report.
    """
    db = get_db()
    doc = await get_interviewee_by_token(token)
    if not doc:
        raise ValueError("Invalid interview link")
    if doc.get("status") in {"completed", "failed"}:
        return {"recorded": False, "reason": "session_closed"}

    now = datetime.utcnow()
    event = {
        "type": (event_type or "tab_leave")[:40],
        "detail": (detail or "")[:200],
        "at": now.isoformat(),
        "question_index": int(doc.get("session_current_index") or 0),
    }
    leave_types = {"tab_leave", "window_blur", "page_hide", "visibility_hidden"}
    inc = {"proctoring.event_count": 1}
    if event["type"] in leave_types:
        inc["proctoring.tab_leave_count"] = 1

    await db.interviewees.update_one(
        {"_id": doc["_id"]},
        {
            "$push": {"proctoring.events": {"$each": [event], "$slice": -50}},
            "$inc": inc,
            "$set": {
                "proctoring.last_event_at": now,
                "proctoring.last_event_type": event["type"],
                "updated_at": now,
            },
        },
    )
    updated = await get_interviewee_by_token(token)
    proctoring = (updated or {}).get("proctoring") or {}
    return {
        "recorded": True,
        "tab_leave_count": int(proctoring.get("tab_leave_count") or 0),
        "event_count": int(proctoring.get("event_count") or 0),
    }


async def append_live_metrics(token: str, face_visible: bool, voice_energy: float) -> None:
    db = get_db()
    doc = await get_interviewee_by_token(token)
    if not doc:
        raise ValueError("Invalid interview link")

    now = datetime.utcnow().isoformat()
    await db.interviewees.update_one(
        {"_id": doc["_id"]},
        {
            "$push": {
                "emotion_data.frames": {
                    "ts": now,
                    "face_visible": bool(face_visible),
                },
                "voice_data.samples": {
                    "ts": now,
                    "energy": float(voice_energy),
                },
            },
            "$set": {"updated_at": datetime.utcnow()},
        },
    )


async def queue_face_emotion_frame(token: str, frame_b64: str) -> None:
    try:
        db = get_db()
        doc = await get_interviewee_by_token(token)
        if not doc:
            return
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(_executor, _analyze_face_emotion, frame_b64)
        if not result:
            return
        ts = str(result.get("timestamp") or datetime.utcnow().isoformat())
        image_url = _write_face_asset(str(doc["_id"]), frame_b64, ts)
        if image_url:
            result["image_url"] = image_url
            result["image"] = image_url

        # Identity check vs enrolled apply-form photo (DeepFace SFace)
        enrolled = doc.get("photo_path")
        photo_b64 = doc.get("photo_base64")
        samples = ((doc.get("face_match") or {}).get("samples") or [])
        has_enroll = bool(enrolled or photo_b64)
        # Check more often early in the session (up to 12 samples).
        should_check = has_enroll and (len(samples) < 12) and (datetime.utcnow().second % 4 == 0)
        if should_check:
            from .face_identity_service import match_live_frame_to_photo
            match = await loop.run_in_executor(
                _executor,
                match_live_frame_to_photo,
                enrolled,
                frame_b64,
                photo_b64,
            )
            if match:
                result["face_match_pct"] = match["match_pct"]
                result["face_verified"] = match["verified"]
                sample = {
                    "ts": ts,
                    "match_pct": match["match_pct"],
                    "verified": match["verified"],
                    "distance": match["distance"],
                    "model": match["model"],
                }
                face_match_update = {
                    "face_match.latest_match_pct": match["match_pct"],
                    "face_match.verified": match["verified"],
                    "face_match.model": match["model"],
                    "face_match.enrolled": True,
                    "face_match.last_checked_at": datetime.utcnow(),
                }
                await db.interviewees.update_one(
                    {"_id": doc["_id"]},
                    {
                        "$push": {"face_match.samples": sample},
                        "$set": {**face_match_update, "updated_at": datetime.utcnow()},
                    },
                )

        safe_result = _to_bson_safe(result)
        await db.interviewees.update_one(
            {"_id": doc["_id"]},
            {"$push": {"emotion_data.timeline": safe_result}, "$set": {"updated_at": datetime.utcnow()}},
        )
    except Exception as e:
        print(f"[WARN] face frame storage skipped: {e}")


async def queue_voice_ser(token: str, question_index: int, audio_bytes: bytes) -> None:
    try:
        db = get_db()
        doc = await get_interviewee_by_token(token)
        if not doc:
            return
        result = await asyncio.get_running_loop().run_in_executor(_executor, _analyze_voice_emotion, audio_bytes)
        result["question_index"] = int(question_index)
        result["timestamp"] = datetime.utcnow().isoformat()
        audio_url, signal_image_url = _write_voice_assets(
            str(doc["_id"]),
            int(question_index),
            audio_bytes,
            str(result["timestamp"]),
            str(result.get("predicted_emotion", "neutral")),
            float(result.get("confidence", 0.0)),
            float(result.get("arousal_proxy", 0.5)),
        )
        if audio_url:
            result["audio_url"] = audio_url
        if signal_image_url:
            result["signal_image_url"] = signal_image_url
        safe_result = _to_bson_safe(result)
        await db.interviewees.update_one(
            {"_id": doc["_id"]},
            {"$push": {"voice_data.ser_results": safe_result}, "$set": {"updated_at": datetime.utcnow()}},
        )
    except Exception as e:
        print(f"[WARN] SER storage skipped: {e}")


async def submit_answer_and_get_next(
    token: str,
    answer_text: str,
) -> dict[str, Any]:
    db = get_db()
    doc = await get_interviewee_by_token(token)
    if not doc:
        raise ValueError("Invalid interview link")

    questions = (doc.get("session_questions") or _seed_questions(doc))[:]
    current_idx = int(doc.get("session_current_index") or 0)
    capped_idx = min(current_idx, len(questions) - 1)
    current_question = questions[capped_idx]
    role = doc.get("additional_info") or "this role"
    cv_chunks = doc.get("session_cv_context") or []
    transcript_ok, transcript_reason = _is_transcript_usable(answer_text)
    if not transcript_ok:
        return {
            "completed": False,
            "retry_required": True,
            "retry_message": f"I could not understand clearly: {transcript_reason} Please answer again in a clear voice.",
            "question_index": capped_idx,
            "question": current_question,
            "total_questions": MAX_QUESTIONS,
        }

    try:
        llm = await asyncio.get_running_loop().run_in_executor(
            _executor,
            lambda: _grade_answer_and_generate_next(
                role=role,
                cv_chunks=cv_chunks,
                current_question=current_question,
                transcript=answer_text.strip(),
            ),
        )
    except Exception:
        llm = {
            "knowledge_score": 60,
            "reasoning": "Fallback scoring applied because grading call failed.",
            "next_question": "Can you describe another project relevant to this role?",
        }

    answer_doc = {
        "question_index": capped_idx,
        "question": current_question,
        "answer": answer_text.strip(),
        "answered_at": datetime.utcnow().isoformat(),
        "knowledge_score": llm["knowledge_score"],
        "reasoning": llm["reasoning"],
    }

    next_idx = capped_idx + 1
    is_complete = next_idx >= MAX_QUESTIONS
    if not is_complete:
        if len(questions) <= next_idx:
            questions.append(llm["next_question"])
        else:
            questions[next_idx] = llm["next_question"]

    await db.interviewees.update_one(
        {"_id": doc["_id"]},
        {
            "$push": {"session_answers": answer_doc},
            "$set": {
                "session_current_index": next_idx,
                "session_questions": questions,
                "updated_at": datetime.utcnow(),
            },
        },
    )

    if not is_complete:
        return {
            "completed": False,
            "question_index": next_idx,
            "question": questions[next_idx],
            "total_questions": MAX_QUESTIONS,
            "knowledge_score": llm["knowledge_score"],
            "reasoning": llm["reasoning"],
        }

    updated = await get_interviewee_by_token(token)
    all_answers = (updated or {}).get("session_answers") or []
    per_answer_scores = [int(a.get("knowledge_score", 0)) for a in all_answers]
    knowledge_score = round(mean(per_answer_scores)) if per_answer_scores else 0
    face_timeline = (((updated or {}).get("emotion_data") or {}).get("timeline") or [])
    ser_results = (((updated or {}).get("voice_data") or {}).get("ser_results") or [])
    face_engagement_score = _compute_face_engagement(face_timeline)
    voice_emotion_score = _compute_voice_emotion_score(ser_results)
    final_score = round((knowledge_score * 0.6) + (face_engagement_score * 0.2) + (voice_emotion_score * 0.2))
    recommendation = "Strong" if final_score >= 75 else "Average" if final_score >= 50 else "Weak"
    face_samples = [f for f in face_timeline if f.get("image")]
    arousal_vals = [float(r.get("arousal_proxy", 0.5)) for r in ser_results]
    voice_conf_vals = [float(r.get("confidence", 0.0)) for r in ser_results]

    face_match_doc = (updated or {}).get("face_match") or {}
    match_samples = face_match_doc.get("samples") or []
    match_pcts = [int(s.get("match_pct", 0)) for s in match_samples if s.get("match_pct") is not None]
    avg_match = round(mean(match_pcts)) if match_pcts else None
    identity_report = {
        "enrolled": bool(face_match_doc.get("enrolled") or (updated or {}).get("photo_path")),
        "model": face_match_doc.get("model") or "SFace",
        "avg_match_pct": avg_match,
        "latest_match_pct": face_match_doc.get("latest_match_pct"),
        "verified": bool(face_match_doc.get("verified")) if face_match_doc.get("verified") is not None else (
            avg_match is not None and avg_match >= 70
        ),
        "samples_count": len(match_samples),
        "samples": match_samples[-8:],
    }

    per_answer_breakdown = []
    for a in all_answers:
        q_idx = int(a.get("question_index", -1))
        ser_for_answer = [r for r in ser_results if int(r.get("question_index", -2)) == q_idx]
        per_answer_breakdown.append({
            "question_index": q_idx,
            "question": a.get("question"),
            "transcript": a.get("answer"),
            "knowledge_score": a.get("knowledge_score"),
            "reasoning": a.get("reasoning"),
            "voice_emotion": ser_for_answer[0] if ser_for_answer else None,
        })

    proctoring = (updated or {}).get("proctoring") or {}
    tab_leaves = int(proctoring.get("tab_leave_count") or 0)
    integrity_report = {
        "tab_leave_count": tab_leaves,
        "event_count": int(proctoring.get("event_count") or 0),
        "flagged": tab_leaves > 0,
        "events": (proctoring.get("events") or [])[-20:],
        "summary": (
            f"Candidate left the interview tab/window {tab_leaves} time(s)."
            if tab_leaves > 0
            else "No tab or window leave events detected."
        ),
    }

    report = {
        "knowledge_score": knowledge_score,
        "face_engagement_score": face_engagement_score,
        "voice_emotion_score": voice_emotion_score,
        "final_score": final_score,
        "per_answer_breakdown": per_answer_breakdown,
        "identity_report": identity_report,
        "integrity_report": integrity_report,
        "face_report": {
            "timeline_count": len(face_timeline),
            "emotion_distribution": _emotion_distribution(face_timeline),
            "sample_images": face_samples[-6:],
        },
        "voice_report": {
            "samples_count": len(ser_results),
            "emotion_distribution": _voice_distribution(ser_results),
            "avg_confidence": round(mean(voice_conf_vals), 4) if voice_conf_vals else 0.0,
            "avg_arousal_proxy": round(mean(arousal_vals), 4) if arousal_vals else 0.0,
            "arousal_min": round(min(arousal_vals), 4) if arousal_vals else 0.0,
            "arousal_max": round(max(arousal_vals), 4) if arousal_vals else 0.0,
            "per_answer_ser": ser_results,
        },
        "recommendation": recommendation,
    }
    identity_note = (
        f" Face match {avg_match}%." if avg_match is not None else " Face match N/A."
    )
    await db.interviewees.update_one(
        {"_id": doc["_id"]},
        {
            "$set": {
                "status": "completed",
                "completed_at": datetime.utcnow(),
                "ai_score": final_score,
                "voice_score": voice_emotion_score,
                "emotion_dominant": "engaged" if face_engagement_score >= 60 else "neutral",
                "summary": (
                    f"Recommendation: {recommendation}. Knowledge {knowledge_score}, "
                    f"face {face_engagement_score}, voice {voice_emotion_score}.{identity_note}"
                ),
                "score_report": report,
                "face_match.avg_match_pct": avg_match,
                "updated_at": datetime.utcnow(),
            }
        },
    )
    return {"completed": True, "message": "Interview completed successfully.", "report": report}
