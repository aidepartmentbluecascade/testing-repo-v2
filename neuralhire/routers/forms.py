"""
NeuralHire — Public Apply Forms
GET  /api/v1/forms/{form_id}          → form schema
POST /api/v1/forms/{form_id}/submit   → candidate application
"""
from fastapi import APIRouter, File, Form, UploadFile, HTTPException, Request, status
from typing import Optional

from ..services.apply_form_service import get_apply_form_public, submit_apply_form
from ..utils.rate_limit import client_ip, limiter

router = APIRouter(prefix="/api/v1/forms", tags=["Apply Forms"])


@router.get("/{form_id}")
async def get_form(form_id: str):
    form = await get_apply_form_public(form_id)
    if not form:
        raise HTTPException(status_code=404, detail="Form not found or turned off")
    return form


@router.post("/{form_id}/submit", status_code=status.HTTP_201_CREATED)
async def submit_form(
    form_id: str,
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    cv: UploadFile = File(...),
    photo: Optional[UploadFile] = File(None),
    phone: Optional[str] = Form(None),
    additional: Optional[str] = Form(None),
):
    ip = client_ip(request)
    # Burst protection + temporary IP block on abuse
    limiter.check(
        f"form:submit:{ip}",
        limit=8,
        window_sec=3600,
        block_sec=3600,
        detail="Too many form submissions from this IP.",
    )
    limiter.check(
        f"form:burst:{ip}",
        limit=3,
        window_sec=60,
        block_sec=300,
        detail="Submission rate too high from this IP.",
    )

    file_bytes = await cv.read()
    photo_bytes = await photo.read() if photo is not None else None
    values = {
        "name": name,
        "email": email,
        "phone": phone,
        "additional": additional,
        "submit_ip": ip,
    }
    if additional:
        try:
            import json
            extra = json.loads(additional)
            if isinstance(extra, dict):
                values.update(extra)
        except Exception:
            values["notes"] = additional

    try:
        result = await submit_apply_form(
            form_id=form_id,
            values=values,
            cv_file=file_bytes,
            cv_filename=cv.filename or "cv.pdf",
            content_type=cv.content_type,
            photo_file=photo_bytes,
            photo_filename=(photo.filename if photo else None) or "photo.jpg",
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        print(f"[ERROR] Form submit failed: {e}")
        raise HTTPException(status_code=500, detail="Submission failed. Please try again.")
