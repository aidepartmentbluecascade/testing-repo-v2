"""
NeuralHire — Ingest Router
THE main public API endpoint.
Companies POST candidate CVs here after their own ATS/webhook fires.

Route: POST /api/v1/ingest
Auth: API key via Authorization: Bearer nh_live_<key>  (NOT JWT)
"""
import os
import asyncio
from datetime import datetime
from typing import Optional

import aiofiles
from fastapi import APIRouter, File, Form, HTTPException, Security, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..config import settings
from ..database import get_db
from ..utils.api_key_generator import generate_interview_token
from ..services.email_service import send_interview_link_email
from ..services.rag_service import extract_cv_text, chunk_text, index_cv_chunks

router = APIRouter(prefix="/api/v1", tags=["Ingest"])
api_key_bearer = HTTPBearer(auto_error=False)

# ── Allowed CV MIME types ─────────────────────────────────────────────────────
ALLOWED_MIME = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx"}


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_interviewee(
    # ── Auth ──
    credentials: HTTPAuthorizationCredentials = Security(api_key_bearer),

    # ── Required fields ──
    applicant_name: Optional[str] = Form(None, description="Candidate full name"),
    name: Optional[str] = Form(None, description="Backwards-compatible candidate full name"),
    email: str = Form(..., description="Candidate email address"),
    cv: UploadFile = File(..., description="CV file — PDF or DOCX only"),

    # ── Optional ──
    number: Optional[str] = Form(None, description="Candidate phone number (optional)"),
    additional_info: Optional[str] = Form(None, description="Role or extra context"),
):
    """
    **Main ingest endpoint** — called by the company's own system.

    **Flow:**
    1. Extract & validate API key from Authorization header
    2. Look up company, check account is active
    3. Enforce monthly interview limit
    4. Validate CV MIME type (PDF/DOCX only)
    5. Save CV to disk
    6. Create interviewee document in MongoDB
    7. Generate one-time interview token + link
    8. Increment company monthly usage counter
    9. Email interview link to candidate
    10. Return success payload

    **HTTP errors:**
    - `401` — missing / invalid API key
    - `403` — account suspended or monthly limit exceeded
    - `422` — invalid CV file type
    """
    db = get_db()

    # ── 1. Extract API key ────────────────────────────────────────────────────
    if not credentials or (credentials.scheme or "").lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header must be: Bearer nh_live_<key>",
        )
    api_key = (credentials.credentials or "").strip()
    if not api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key missing")

    # ── 2. Look up company ────────────────────────────────────────────────────
    from ..services.api_key_service import validate_api_key
    company = await validate_api_key(api_key)
    if not company:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    if not company.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")

    company_id = str(company["_id"])

    # ── 3. Monthly limit ──────────────────────────────────────────────────────
    if company["monthly_count"] >= company["monthly_limit"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Monthly limit of {company['monthly_limit']} interviews reached. "
                "Upgrade your plan at neuralhire.com/billing"
            ),
        )

    # ── 4. Validate candidate and CV file ────────────────────────────────────
    candidate_name = (applicant_name or name or "").strip()
    if not candidate_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Candidate name is required (use applicant_name).",
        )

    file_ext = os.path.splitext(cv.filename or "")[1].lower()
    if cv.content_type not in ALLOWED_MIME and file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"CV must be PDF or DOCX. Received: {cv.content_type}",
        )

    # ── 5. Save CV to disk ────────────────────────────────────────────────────
    os.makedirs(settings.cv_upload_dir, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{company_id}_{timestamp}_{cv.filename}"
    cv_path = os.path.join(settings.cv_upload_dir, safe_filename)

    file_bytes = await cv.read()
    async with aiofiles.open(cv_path, "wb") as out_file:
        await out_file.write(file_bytes)

    # ── 6. Generate interview token + link ────────────────────────────────────
    interview_token = generate_interview_token()
    interview_link = f"{settings.base_url}/interview/{interview_token}"

    # ── 7. Create interviewee document ────────────────────────────────────────
    now = datetime.utcnow()
    interviewee_doc = {
        "company_id": company_id,
        "api_key": api_key,
        # Candidate info
        "name": candidate_name,
        "email": email,
        "number": number,
        "cv_url": cv_path,
        "cv_filename": cv.filename,
        "additional_info": additional_info,
        # Interview lifecycle
        "status": "queued",
        "interview_token": interview_token,
        "interview_link": interview_link,
        "scheduled_at": None,
        "started_at": None,
        "completed_at": None,
        # Results (filled later by AI engine)
        "ai_score": None,
        "emotion_dominant": None,
        "emotion_data": None,
        "voice_score": None,
        "summary": None,
        "report_url": None,
        "rag_status": "pending",
        "rag_chunks": 0,
        "rag_error": None,
        # Timestamps
        "created_at": now,
        "updated_at": now,
    }
    result = await db.interviewees.insert_one(interviewee_doc)
    interviewee_id = str(result.inserted_id)

    # ── 8.5 Index CV in Qdrant for RAG ───────────────────────────────────────
    rag_status = "skipped"
    rag_chunks = 0
    rag_error = None
    try:
        cv_text = await asyncio.to_thread(extract_cv_text, file_bytes, cv.filename or "")
        chunks = chunk_text(cv_text)
        rag_chunks = await asyncio.to_thread(
            index_cv_chunks,
            company_id=company_id,
            interviewee_id=interviewee_id,
            applicant_name=candidate_name,
            applicant_email=email,
            applicant_number=number,
            cv_filename=cv.filename or "",
            chunks=chunks,
        )
        rag_status = "indexed" if rag_chunks > 0 else "empty_document"
    except Exception as e:
        rag_status = "failed"
        rag_error = str(e)
        print(f"[WARN] RAG indexing failed for {email}: {e}")

    await db.interviewees.update_one(
        {"_id": result.inserted_id},
        {
            "$set": {
                "rag_status": rag_status,
                "rag_chunks": rag_chunks,
                "rag_error": rag_error,
                "updated_at": datetime.utcnow(),
            }
        },
    )

    # ── 9. Increment company counters ─────────────────────────────────────────
    await db.companies.update_one(
        {"_id": company["_id"]},
        {
            "$inc": {"monthly_count": 1, "interview_count": 1},
            "$set": {"updated_at": now},
        },
    )

    # ── 10. Email the interview link to candidate ─────────────────────────────
    try:
        await send_interview_link_email(
            to_email=email,
            candidate_name=candidate_name,
            company_name=company["company_name"],
            role=additional_info or "the position you applied for",
            interview_link=interview_link,
            scheduled_time="Within the next 48 hours",
        )
    except Exception as e:
        print(f"[WARN] Candidate email failed for {email}: {e}")
        # Don't fail the ingest — log and continue

    # ── 11. Return success ────────────────────────────────────────────────────
    return {
        "success": True,
        "interviewee_id": interviewee_id,
        "name": candidate_name,
        "email": email,
        "number": number,
        "status": "queued",
        "rag_status": rag_status,
        "rag_chunks": rag_chunks,
        "interview_link": interview_link,
        "message": f"Candidate queued. Interview link emailed to {email}.",
    }
