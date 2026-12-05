"""
NeuralHire — Dashboard Router
All protected endpoints for the company dashboard.
Routes: /api/v1/dashboard/*   (all require valid JWT)
"""
from fastapi import APIRouter, Depends, HTTPException, status
from bson import ObjectId
from ..utils.jwt_handler import get_current_company
from ..services.company_service import (
    get_company_by_id,
    get_dashboard_stats,
    get_recent_interviewees,
    get_paginated_interviewees,
    update_company,
)
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Any

from ..services.api_key_service import (
    regenerate_company_api_key,
    list_company_api_keys,
    create_named_api_key,
    revoke_named_api_key,
)
from ..services.gmail_connector_service import (
    save_gmail_credentials,
    test_gmail_connection,
    get_gmail_status,
)
from ..services.apply_form_service import (
    create_apply_form,
    list_apply_forms,
    set_apply_form_active,
)
from ..database import get_db
from ..models.company import CompanyUpdateRequest


class CreateApiKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    expires_in_days: Optional[int] = Field(default=90, ge=1, le=3650)


class GmailConnectRequest(BaseModel):
    gmail_name: str = Field(..., min_length=1, max_length=120)
    gmail_email: EmailStr
    app_password: str = Field(..., min_length=8, max_length=64)


class ApplyFormCreateRequest(BaseModel):
    title: str = "Job Application"
    button_label: str = "Submit application"
    accent_color: str = "#C0392B"
    success_message: str = "Thank you. You will receive a message shortly for the interview."
    fields: Optional[List[dict[str, Any]]] = None


class ApplyFormActiveRequest(BaseModel):
    is_active: bool

router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"],
)


def _serialize_for_json(value):
    """Recursively convert Mongo values to JSON-safe primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, list):
        return [_serialize_for_json(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialize_for_json(v) for k, v in value.items()}
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            return value
    return value


@router.get("/stats")
async def dashboard_stats(current: dict = Depends(get_current_company)):
    """
    Returns aggregate stats + company metadata for the dashboard.
    Used to populate stat cards and API key panel.
    """
    company_id = current["sub"]
    stats = await get_dashboard_stats(company_id)
    company = await get_company_by_id(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return {
        **stats,
        "company_name": company["company_name"],
        "email": company["email"],
        "plan": company["plan"],
        "industry": company.get("industry"),
        "company_size": company.get("company_size"),
        "country": company.get("country"),
        "website": company.get("website"),
        "monthly_count": company["monthly_count"],
        "monthly_limit": company["monthly_limit"],
        "api_key": company["api_key"],
        "webhook_url": company.get("webhook_url"),
    }


@router.get("/interviewees")
async def list_interviewees(
    status: str = None,
    limit: int = 20,
    skip: int = 0,
    current: dict = Depends(get_current_company),
):
    """
    Paginated interviewees list for the pipeline table.
    Filter by: status=queued|scheduled|in_progress|completed|failed
    """
    company_id = current["sub"]
    total, docs = await get_paginated_interviewees(
        company_id=company_id,
        status_filter=status,
        limit=min(limit, 100),  # cap at 100
        skip=skip,
    )
    # Serialize ObjectIds and datetimes
    for doc in docs:
        doc["_id"] = str(doc["_id"])
        for date_field in ("created_at", "updated_at", "scheduled_at", "started_at", "completed_at"):
            if doc.get(date_field):
                doc[date_field] = doc[date_field].isoformat()
    return {"total": total, "skip": skip, "limit": limit, "interviewees": docs}


@router.get("/activity")
async def recent_activity(current: dict = Depends(get_current_company)):
    """Last 10 events for the live activity feed."""
    company_id = current["sub"]
    items = await get_recent_interviewees(company_id, limit=10)
    for item in items:
        item["_id"] = str(item["_id"])
        if item.get("created_at"):
            item["created_at"] = item["created_at"].isoformat()
    return {"activity": items}


@router.get("/api-key")
async def get_api_key(current: dict = Depends(get_current_company)):
    """Returns the company API key + usage stats."""
    company = await get_company_by_id(current["sub"])
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return {
        "api_key": company["api_key"],
        "monthly_count": company["monthly_count"],
        "monthly_limit": company["monthly_limit"],
    }


@router.get("/api-keys")
async def list_api_keys(current: dict = Depends(get_current_company)):
    keys = await list_company_api_keys(current["sub"])
    return {"keys": keys}


@router.post("/api-keys")
async def create_api_key(data: CreateApiKeyRequest, current: dict = Depends(get_current_company)):
    entry = await create_named_api_key(current["sub"], data.name, data.expires_in_days)
    return {"success": True, "key": entry}


@router.delete("/api-keys/{key_id}")
async def delete_api_key(key_id: str, current: dict = Depends(get_current_company)):
    if key_id == "primary":
        raise HTTPException(status_code=400, detail="Primary key cannot be revoked. Regenerate it instead.")
    ok = await revoke_named_api_key(current["sub"], key_id)
    if not ok:
        raise HTTPException(status_code=404, detail="API key not found")
    return {"success": True}


@router.post("/api-key/regenerate")
async def regenerate_key(current: dict = Depends(get_current_company)):
    """
    Instantly generates a new API key for the company.
    The old key stops working immediately.
    """
    new_key = await regenerate_company_api_key(current["sub"])
    return {"success": True, "new_api_key": new_key}


@router.get("/gmail")
async def gmail_status(current: dict = Depends(get_current_company)):
    try:
        return await get_gmail_status(current["sub"])
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/gmail/connect")
async def gmail_connect(data: GmailConnectRequest, current: dict = Depends(get_current_company)):
    result = await save_gmail_credentials(
        current["sub"],
        data.gmail_name,
        str(data.gmail_email),
        data.app_password,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message") or "Gmail connection failed")
    return result


@router.post("/gmail/test")
async def gmail_test(current: dict = Depends(get_current_company)):
    result = await test_gmail_connection(current["sub"])
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("message") or "Gmail test failed")
    return result


@router.get("/forms")
async def dashboard_list_forms(current: dict = Depends(get_current_company)):
    forms = await list_apply_forms(current["sub"])
    return {"forms": forms}


@router.post("/forms")
async def dashboard_create_form(data: ApplyFormCreateRequest, current: dict = Depends(get_current_company)):
    form = await create_apply_form(current["sub"], data.model_dump())
    return {"success": True, "form": form}


@router.patch("/forms/{form_id}/active")
async def dashboard_set_form_active(
    form_id: str,
    data: ApplyFormActiveRequest,
    current: dict = Depends(get_current_company),
):
    """Turn an apply form on (accepting submissions) or off."""
    try:
        form = await set_apply_form_active(current["sub"], form_id, data.is_active)
        return {"success": True, "form": form}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/profile")
async def update_profile(
    data: CompanyUpdateRequest,
    current: dict = Depends(get_current_company),
):
    """Update company profile fields (name, industry, webhook URL, etc.)."""
    fields = {k: v for k, v in data.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")
    success = await update_company(current["sub"], fields)
    return {"success": success}


@router.get("/webhook/status")
async def webhook_status(current: dict = Depends(get_current_company)):
    """
    Returns recent webhook delivery logs from the interviewees collection.
    (Simplified — in production, a separate webhook_logs collection would be used.)
    """
    db = get_db()
    company_id = current["sub"]
    company = await get_company_by_id(company_id)

    # Recent ingest events as proxy for webhook activity
    cursor = (
        db.interviewees
        .find({"company_id": company_id}, {"name": 1, "email": 1, "status": 1, "created_at": 1})
        .sort("created_at", -1)
        .limit(20)
    )
    docs = await cursor.to_list(20)
    for d in docs:
        d["_id"] = str(d["_id"])
        if d.get("created_at"):
            d["created_at"] = d["created_at"].isoformat()

    return {
        "webhook_url": company.get("webhook_url"),
        "recent_events": docs,
    }


@router.get("/interviewees/{interviewee_id}/report")
async def interview_report(interviewee_id: str, current: dict = Depends(get_current_company)):
    """Full score report for the View Report modal."""
    if not ObjectId.is_valid(interviewee_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid interviewee id")

    db = get_db()
    doc = await db.interviewees.find_one(
        {"_id": ObjectId(interviewee_id), "company_id": current["sub"]},
        {
            "name": 1,
            "email": 1,
            "status": 1,
            "ai_score": 1,
            "voice_score": 1,
            "emotion_dominant": 1,
            "summary": 1,
            "score_report": 1,
            "face_match": 1,
            "photo_path": 1,
            "session_answers": 1,
        },
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interviewee not found")

    report = doc.get("score_report") or {}
    # Backfill top-level scores if an older/partial report is missing them
    if report.get("knowledge_score") is None and doc.get("session_answers"):
        scores = [a.get("knowledge_score") for a in doc["session_answers"] if a.get("knowledge_score") is not None]
        if scores:
            report["knowledge_score"] = round(sum(scores) / len(scores))
    if report.get("final_score") is None and doc.get("ai_score") is not None:
        report["final_score"] = doc["ai_score"]
    if report.get("voice_emotion_score") is None and doc.get("voice_score") is not None:
        report["voice_emotion_score"] = doc["voice_score"]

    face_match = doc.get("face_match") or {}
    identity = report.get("identity_report") or {}
    if not identity.get("enrolled"):
        identity["enrolled"] = bool(face_match.get("enrolled") or doc.get("photo_path"))
    if identity.get("avg_match_pct") is None and face_match.get("avg_match_pct") is not None:
        identity["avg_match_pct"] = face_match.get("avg_match_pct")
    if identity.get("latest_match_pct") is None:
        identity["latest_match_pct"] = face_match.get("latest_match_pct")
    if identity.get("model") is None:
        identity["model"] = face_match.get("model") or "SFace"
    if identity.get("samples_count") is None:
        identity["samples_count"] = len(face_match.get("samples") or [])
    if identity.get("verified") is None:
        identity["verified"] = face_match.get("verified")
    report["identity_report"] = identity

    # Prefer stored per-answer breakdown; else build from session_answers
    if not report.get("per_answer_breakdown") and doc.get("session_answers"):
        report["per_answer_breakdown"] = [
            {
                "question_index": a.get("question_index"),
                "question": a.get("question"),
                "transcript": a.get("answer"),
                "knowledge_score": a.get("knowledge_score"),
                "reasoning": a.get("reasoning"),
            }
            for a in doc["session_answers"]
        ]

    safe = _serialize_for_json({
        "_id": str(doc["_id"]),
        "name": doc.get("name"),
        "email": doc.get("email"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "score_report": report,
        "face_match": face_match,
    })
    return {"report": safe}


@router.get("/interviewees/{interviewee_id}/playback")
async def interview_playback(interviewee_id: str, current: dict = Depends(get_current_company)):
    """
    Detailed session playback payload for one interviewee.
    """
    if not ObjectId.is_valid(interviewee_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid interviewee id")

    db = get_db()
    doc = await db.interviewees.find_one(
        {"_id": ObjectId(interviewee_id), "company_id": current["sub"]},
        {
            "name": 1,
            "email": 1,
            "status": 1,
            "created_at": 1,
            "started_at": 1,
            "completed_at": 1,
            "session_questions": 1,
            "session_answers": 1,
            "emotion_data.timeline": 1,
            "voice_data.ser_results": 1,
            "score_report": 1,
            "face_match": 1,
            "photo_path": 1,
        },
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interviewee not found")

    safe_doc = _serialize_for_json(doc)
    safe_doc["_id"] = str(doc["_id"])
    return {"playback": safe_doc}
