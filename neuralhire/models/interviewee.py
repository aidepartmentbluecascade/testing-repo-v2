"""
NeuralHire — Interviewee Pydantic Models
Schemas for candidate ingest and status responses.
"""
from pydantic import BaseModel, EmailStr
from typing import Optional, Dict, Any


class IntervieweeIngestRequest(BaseModel):
    """
    Validated fields from the multipart/form-data ingest request.
    The CV file (UploadFile) is handled separately in the router.
    """
    name: str
    email: EmailStr
    additional_info: Optional[str] = None


class IntervieweeResponse(BaseModel):
    id: str
    name: str
    email: str
    status: str
    interview_link: str
    scheduled_at: Optional[str] = None
    message: str


class IntervieweeStatusUpdate(BaseModel):
    """Used internally or by the AI interview engine to update status."""
    status: str                         # queued|scheduled|in_progress|completed|failed
    ai_score: Optional[int] = None      # 0–100
    emotion_dominant: Optional[str] = None
    emotion_data: Optional[Dict[str, Any]] = None
    voice_score: Optional[int] = None
    summary: Optional[str] = None
    report_url: Optional[str] = None


class IntervieweeSummary(BaseModel):
    """Lightweight view for table rows in dashboard."""
    id: str
    name: str
    email: str
    status: str
    ai_score: Optional[int] = None
    emotion_dominant: Optional[str] = None
    interview_link: str
    created_at: str
