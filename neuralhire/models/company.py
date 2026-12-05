"""
NeuralHire — Company Pydantic Models
Request/response schemas for company endpoints.
"""
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional
from datetime import datetime


# ── Requests ──────────────────────────────────────────────────────────────────

class CompanySignupRequest(BaseModel):
    company_name: str
    email: EmailStr
    password: str               # plain — hashed in service layer
    industry: Optional[str] = None
    company_size: Optional[str] = None
    country: Optional[str] = None
    website: Optional[str] = None

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("Password must be at least 6 characters")
        return v

    @field_validator("company_name")
    @classmethod
    def company_name_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Company name is required")
        return v.strip()


class CompanyLoginRequest(BaseModel):
    email: EmailStr
    password: str


class CompanyUpdateRequest(BaseModel):
    company_name: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None
    country: Optional[str] = None
    website: Optional[str] = None
    webhook_url: Optional[str] = None


# ── Responses ─────────────────────────────────────────────────────────────────

class CompanyResponse(BaseModel):
    id: str
    company_name: str
    email: str
    plan: str
    api_key: str
    is_verified: bool
    created_at: datetime


class CompanyDashboardData(BaseModel):
    company_name: str
    plan: str
    api_key: str
    monthly_count: int
    monthly_limit: int
    total_applicants: int
    interviews_completed: int
    interviews_in_progress: int
    avg_score: Optional[float] = None
