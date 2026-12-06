"""
NeuralHire — Apply Form Service
Companies design forms; candidates open a public share link and submit.
"""
import os
import base64
import secrets
import asyncio
from datetime import datetime
from typing import Any
from bson import ObjectId

import aiofiles

from ..config import settings
from ..database import get_db
from ..utils.api_key_generator import generate_interview_token
from ..services.email_service import send_interview_link_email
from ..services.rag_service import extract_cv_text, chunk_text, index_cv_chunks


DEFAULT_FIELDS = [
    {"id": "name", "label": "Full name", "type": "text", "required": True, "builtin": True},
    {"id": "email", "label": "Email", "type": "email", "required": True, "builtin": True},
    {"id": "photo", "label": "Photo (for face match)", "type": "photo", "required": True, "builtin": True},
    {"id": "cv", "label": "CV upload", "type": "file", "required": True, "builtin": True},
]

ALLOWED_FIELD_TYPES = (
    "text", "email", "tel", "textarea", "select", "number", "url", "date", "photo", "file",
)


def _public_id() -> str:
    return secrets.token_urlsafe(10)


async def create_apply_form(company_id: str, payload: dict) -> dict:
    db = get_db()
    company = await db.companies.find_one({"_id": ObjectId(company_id)})
    if not company:
        raise ValueError("Company not found")

    fields = payload.get("fields") or DEFAULT_FIELDS
    # Always keep builtins first
    builtins = [f for f in DEFAULT_FIELDS]
    custom = [
        {
            "id": f.get("id") or secrets.token_hex(4),
            "label": (f.get("label") or "Field").strip()[:80],
            "type": f.get("type") if f.get("type") in ALLOWED_FIELD_TYPES else "text",
            "required": bool(f.get("required")),
            "options": f.get("options") or [],
            "builtin": False,
        }
        for f in fields
        if not f.get("builtin") and f.get("id") not in ("name", "email", "cv", "photo")
    ]
    now = datetime.utcnow()
    form_id = _public_id()
    doc = {
        "form_id": form_id,
        "company_id": company_id,
        "title": (payload.get("title") or "Job Application").strip()[:120],
        "button_label": (payload.get("button_label") or "Submit application").strip()[:60],
        "accent_color": payload.get("accent_color") or "#C0392B",
        "success_message": payload.get("success_message")
        or "Thank you. You will receive a message shortly for the interview.",
        "fields": builtins + custom,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    await db.apply_forms.insert_one(doc)
    return serialize_form(doc, include_admin=True)


async def list_apply_forms(company_id: str) -> list[dict]:
    db = get_db()
    cursor = db.apply_forms.find({"company_id": company_id}).sort("created_at", -1)
    docs = await cursor.to_list(50)
    return [serialize_form(d, include_admin=True) for d in docs]


async def set_apply_form_active(company_id: str, form_id: str, is_active: bool) -> dict:
    """Turn a published apply form on or off for the owning company."""
    db = get_db()
    doc = await db.apply_forms.find_one({"form_id": form_id, "company_id": company_id})
    if not doc:
        raise ValueError("Form not found")
    await db.apply_forms.update_one(
        {"_id": doc["_id"]},
        {"$set": {"is_active": bool(is_active), "updated_at": datetime.utcnow()}},
    )
    doc["is_active"] = bool(is_active)
    return serialize_form(doc, include_admin=True)


async def get_apply_form_public(form_id: str) -> dict | None:
    db = get_db()
    doc = await db.apply_forms.find_one({"form_id": form_id, "is_active": True})
    if not doc:
        return None
    company = await db.companies.find_one({"_id": ObjectId(doc["company_id"])})
    out = serialize_form(doc, include_admin=False)
    out["company_name"] = (company or {}).get("company_name") or "NeuralHire"
    return out


def serialize_form(doc: dict, include_admin: bool = False) -> dict:
    base = settings.base_url.rstrip("/")
    data = {
        "form_id": doc["form_id"],
        "title": doc.get("title"),
        "button_label": doc.get("button_label"),
        "accent_color": doc.get("accent_color"),
        "success_message": doc.get("success_message"),
        "fields": doc.get("fields") or DEFAULT_FIELDS,
        "share_url": f"{base}/apply/{doc['form_id']}",
        "is_active": doc.get("is_active", True),
    }
    if include_admin:
        data["company_id"] = doc.get("company_id")
        created = doc.get("created_at")
        data["created_at"] = created.isoformat() if hasattr(created, "isoformat") else created
    return data


async def submit_apply_form(
    form_id: str,
    values: dict[str, Any],
    cv_file,
    cv_filename: str,
    content_type: str | None,
    photo_file=None,
    photo_filename: str | None = None,
) -> dict:
    db = get_db()
    form = await db.apply_forms.find_one({"form_id": form_id, "is_active": True})
    if not form:
        raise ValueError("Form not found or inactive")

    company = await db.companies.find_one({"_id": ObjectId(form["company_id"])})
    if not company or not company.get("is_active", True):
        raise ValueError("Company unavailable")

    if company["monthly_count"] >= company["monthly_limit"]:
        raise ValueError("Monthly interview limit reached for this company")

    name = (values.get("name") or "").strip()
    email = (values.get("email") or "").strip().lower()
    if not name or not email:
        raise ValueError("Name and email are required")
    if not cv_file:
        raise ValueError("CV file is required")

    # One submission per email per form
    already = await db.interviewees.find_one(
        {"form_id": form_id, "email": email},
        {"_id": 1},
    )
    if already:
        raise ValueError("You have already submitted this application with this email.")

    # Photo is required when form includes a photo field
    needs_photo = any((f.get("id") == "photo" or f.get("type") == "photo") for f in (form.get("fields") or []))
    if needs_photo and not photo_file:
        raise ValueError("Photo is required for face matching")

    allowed_ext = {".pdf", ".doc", ".docx"}
    file_ext = os.path.splitext(cv_filename or "")[1].lower()
    if file_ext not in allowed_ext:
        raise ValueError("CV must be PDF or DOCX")

    company_id = str(company["_id"])
    os.makedirs(settings.cv_upload_dir, exist_ok=True)
    photo_dir = os.path.join(settings.cv_upload_dir, "photos")
    os.makedirs(photo_dir, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{company_id}_{timestamp}_{cv_filename}"
    cv_path = os.path.join(settings.cv_upload_dir, safe_filename)
    async with aiofiles.open(cv_path, "wb") as out_file:
        await out_file.write(cv_file)

    photo_path = None
    photo_base64 = None
    if photo_file:
        photo_ext = os.path.splitext(photo_filename or "photo.jpg")[1].lower() or ".jpg"
        if photo_ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise ValueError("Photo must be JPG, PNG, or WEBP")
        photo_path = os.path.join(photo_dir, f"{company_id}_{timestamp}_face{photo_ext}")
        async with aiofiles.open(photo_path, "wb") as out_photo:
            await out_photo.write(photo_file)
        # Persist in Mongo too — Render disk is ephemeral; face match must survive restarts.
        mime = "image/jpeg"
        if photo_ext == ".png":
            mime = "image/png"
        elif photo_ext == ".webp":
            mime = "image/webp"
        photo_base64 = f"data:{mime};base64," + base64.b64encode(photo_file).decode("ascii")

    interview_token = generate_interview_token()
    interview_link = f"{settings.base_url}/interview/{interview_token}"
    now = datetime.utcnow()

    custom_answers = {
        k: v for k, v in values.items()
        if k not in ("name", "email", "cv", "photo") and v not in (None, "")
    }

    interviewee_doc = {
        "company_id": company_id,
        "api_key": company.get("api_key"),
        "name": name,
        "email": email,
        "number": values.get("phone") or values.get("number"),
        "cv_url": cv_path,
        "cv_filename": cv_filename,
        "photo_path": photo_path,
        "photo_base64": photo_base64,
        "face_match": {
            "model": "SFace",
            "enrolled": bool(photo_path or photo_base64),
            "latest_match_pct": None,
            "verified": None,
            "samples": [],
        },
        "additional_info": form.get("title") or "Apply form",
        "form_id": form_id,
        "form_title": form.get("title") or "Apply form",
        "form_answers": custom_answers,
        "submit_ip": values.get("submit_ip"),
        "status": "queued",
        "interview_token": interview_token,
        "interview_link": interview_link,
        "source": "embed_form",
        "rag_status": "pending",
        "rag_chunks": 0,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await db.interviewees.insert_one(interviewee_doc)
    except Exception as e:
        # Unique index (form_id, email) race / duplicate
        if "duplicate key" in str(e).lower() or getattr(e, "code", None) == 11000:
            raise ValueError("You have already submitted this application with this email.")
        raise
    interviewee_id = str(result.inserted_id)

    rag_status = "skipped"
    rag_chunks = 0
    try:
        cv_text = await asyncio.to_thread(extract_cv_text, cv_file, cv_filename or "")
        chunks = chunk_text(cv_text)
        rag_chunks = await asyncio.to_thread(
            index_cv_chunks,
            company_id=company_id,
            interviewee_id=interviewee_id,
            applicant_name=name,
            applicant_email=email,
            applicant_number=values.get("phone") or values.get("number"),
            cv_filename=cv_filename or "",
            chunks=chunks,
        )
        rag_status = "indexed" if rag_chunks > 0 else "empty_document"
    except Exception as e:
        rag_status = "failed"
        print(f"[WARN] RAG indexing failed for apply form {email}: {e}")

    await db.interviewees.update_one(
        {"_id": result.inserted_id},
        {"$set": {"rag_status": rag_status, "rag_chunks": rag_chunks, "updated_at": datetime.utcnow()}},
    )
    await db.companies.update_one(
        {"_id": company["_id"]},
        {"$inc": {"monthly_count": 1, "interview_count": 1}, "$set": {"updated_at": now}},
    )

    try:
        await send_interview_link_email(
            to_email=email,
            candidate_name=name,
            company_name=company["company_name"],
            role=form.get("title") or "the position you applied for",
            interview_link=interview_link,
            scheduled_time="Within the next 48 hours",
        )
    except Exception as e:
        print(f"[WARN] Candidate email failed for {email}: {e}")

    return {
        "success": True,
        "message": form.get("success_message")
        or "Thank you. You will receive a message shortly for the interview.",
        "interviewee_id": interviewee_id,
    }
