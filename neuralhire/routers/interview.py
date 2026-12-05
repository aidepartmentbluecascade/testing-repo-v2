"""
NeuralHire — Candidate Interview Router
Public token-based interview session endpoints and page route.
"""
import asyncio
import os

from fastapi import APIRouter, HTTPException, UploadFile, File, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ..services.interview_service import (
    append_live_metrics,
    get_interviewee_by_token,
    queue_face_emotion_frame,
    queue_voice_ser,
    record_proctor_event,
    start_interview_session,
    submit_answer_and_get_next,
)
from ..services.speech_service import transcribe_audio_bytes, synthesize_speech_bytes

router = APIRouter(tags=["Interview"])

_TEMPLATES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "templates"
)


class AnswerRequest(BaseModel):
    answer: str = Field(..., min_length=1)


class MetricsRequest(BaseModel):
    face_visible: bool = False
    voice_energy: float = 0.0


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=400)


class FaceFrameRequest(BaseModel):
    frame: str = Field(..., min_length=16)


class ProctorEventRequest(BaseModel):
    event_type: str = Field(default="tab_leave", min_length=1, max_length=40)
    detail: str = Field(default="", max_length=200)


@router.get("/interview/{token}", response_class=FileResponse)
async def interview_page(token: str):
    doc = await get_interviewee_by_token(token)
    if not doc:
        raise HTTPException(status_code=404, detail="Invalid interview link")
    return FileResponse(os.path.join(_TEMPLATES_DIR, "interviewee.html"), media_type="text/html")


@router.post("/api/v1/interview/{token}/start")
async def start_interview(token: str):
    try:
        data = await start_interview_session(token)
        # Warm first-question TTS once to reduce first-play latency.
        asyncio.create_task(asyncio.to_thread(synthesize_speech_bytes, data.get("question", "")))
        return {"success": True, **data}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Interview start failed: {e}")


@router.post("/api/v1/interview/{token}/answer")
async def submit_answer(token: str, payload: AnswerRequest):
    try:
        result = await submit_answer_and_get_next(token, payload.answer)
        return {"success": True, **result}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Answer processing failed: {e}")


@router.post("/api/v1/interview/{token}/metrics")
async def push_metrics(token: str, payload: MetricsRequest):
    try:
        await append_live_metrics(token, payload.face_visible, payload.voice_energy)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/api/v1/interview/{token}/proctor")
async def push_proctor_event(token: str, payload: ProctorEventRequest):
    """Record tab/window leave events for recruiter integrity review."""
    try:
        data = await record_proctor_event(token, payload.event_type, payload.detail)
        return {"success": True, **data}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Proctor event failed: {e}")


@router.post("/api/v1/interview/{token}/stt")
async def transcribe_interview_audio(token: str, audio: UploadFile = File(...)):
    try:
        doc = await get_interviewee_by_token(token)
        if not doc:
            raise ValueError("Invalid interview link")
        audio_bytes = await audio.read()
        question_index = int(doc.get("session_current_index") or 0)
        asyncio.create_task(queue_voice_ser(token, question_index, audio_bytes))
        text = transcribe_audio_bytes(audio_bytes=audio_bytes, filename=audio.filename or "audio.webm")
        return {"success": True, "text": text, "question_index": question_index}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"STT failed: {e}")


@router.post("/api/v1/interview/{token}/tts")
async def synthesize_interview_question(token: str, payload: TTSRequest):
    try:
        doc = await get_interviewee_by_token(token)
        if not doc:
            raise ValueError("Invalid interview link")
        audio_bytes = synthesize_speech_bytes(payload.text)
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"TTS failed: {e}")


@router.post("/api/v1/interview/{token}/face-frame")
async def push_face_frame(token: str, payload: FaceFrameRequest):
    try:
        doc = await get_interviewee_by_token(token)
        if not doc:
            raise ValueError("Invalid interview link")
        asyncio.create_task(queue_face_emotion_frame(token, payload.frame))
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Face emotion failed: {e}")
