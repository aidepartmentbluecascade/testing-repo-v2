"""
NeuralHire — Platform Admin Router
Operator endpoints: /api/v1/admin/*
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, EmailStr, Field
from typing import Optional

from ..utils.jwt_handler import get_current_admin
from ..services.admin_service import (
    login_admin,
    get_platform_stats,
    list_companies,
    set_company_plan,
    set_company_active,
    remove_company_access,
)

router = APIRouter(prefix="/api/v1/admin", tags=["Platform Admin"])


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class PlanUpdateRequest(BaseModel):
    plan: str = Field(..., min_length=1)


class ActiveUpdateRequest(BaseModel):
    is_active: bool


@router.post("/login")
async def admin_login(data: AdminLoginRequest):
    try:
        return await login_admin(data.email, data.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


@router.get("/stats")
async def admin_stats(_admin: dict = Depends(get_current_admin)):
    return await get_platform_stats()


@router.get("/companies")
async def admin_companies(
    search: Optional[str] = Query(default=None),
    plan: Optional[str] = Query(default=None),
    account_status: Optional[str] = Query(default=None, description="active | suspended"),
    _admin: dict = Depends(get_current_admin),
):
    companies = await list_companies(search=search, plan=plan, status_filter=account_status)
    return {"companies": companies, "total": len(companies)}


@router.patch("/companies/{company_id}/plan")
async def admin_set_plan(
    company_id: str,
    data: PlanUpdateRequest,
    _admin: dict = Depends(get_current_admin),
):
    try:
        company = await set_company_plan(company_id, data.plan)
        return {"success": True, "company": company}
    except ValueError as e:
        raise HTTPException(status_code=404 if "not found" in str(e).lower() else 400, detail=str(e))


@router.patch("/companies/{company_id}/active")
async def admin_set_active(
    company_id: str,
    data: ActiveUpdateRequest,
    _admin: dict = Depends(get_current_admin),
):
    try:
        company = await set_company_active(company_id, data.is_active)
        return {"success": True, "company": company}
    except ValueError as e:
        raise HTTPException(status_code=404 if "not found" in str(e).lower() else 400, detail=str(e))


@router.post("/companies/{company_id}/remove-access")
async def admin_remove_access(
    company_id: str,
    _admin: dict = Depends(get_current_admin),
):
    try:
        company = await remove_company_access(company_id)
        return {"success": True, "company": company}
    except ValueError as e:
        raise HTTPException(status_code=404 if "not found" in str(e).lower() else 400, detail=str(e))
