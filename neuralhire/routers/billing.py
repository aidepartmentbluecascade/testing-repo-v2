"""
NeuralHire — Billing Router
Company checkout + payment confirmation.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..utils.jwt_handler import get_current_company, get_current_admin
from ..services.billing_service import (
    create_checkout_session,
    get_payment,
    confirm_demo_payment,
    confirm_stripe_session,
    list_payments,
    payment_revenue_stats,
)

router = APIRouter(prefix="/api/v1/billing", tags=["Billing"])


class CheckoutRequest(BaseModel):
    plan: str = Field(..., min_length=1)


class ConfirmPaymentRequest(BaseModel):
    payment_id: str
    card_number: str
    card_name: str = ""
    exp_month: str = "12"
    exp_year: str = "2030"
    cvc: str = "123"


class ConfirmStripeRequest(BaseModel):
    session_id: str = Field(..., min_length=5)


@router.post("/checkout")
async def start_checkout(data: CheckoutRequest, current: dict = Depends(get_current_company)):
    try:
        session = await create_checkout_session(current["sub"], data.plan)
        return {"success": True, **session}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/payments/{payment_id}")
async def payment_details(payment_id: str, current: dict = Depends(get_current_company)):
    payment = await get_payment(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.get("company_id") != current["sub"]:
        raise HTTPException(status_code=403, detail="Not your payment")
    return payment


@router.post("/confirm")
async def confirm_payment(data: ConfirmPaymentRequest, current: dict = Depends(get_current_company)):
    try:
        result = await confirm_demo_payment(
            payment_id=data.payment_id,
            company_id=current["sub"],
            card_number=data.card_number,
            card_name=data.card_name,
            exp_month=data.exp_month,
            exp_year=data.exp_year,
            cvc=data.cvc,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/confirm-stripe")
async def confirm_stripe_payment(data: ConfirmStripeRequest, current: dict = Depends(get_current_company)):
    try:
        result = await confirm_stripe_session(data.session_id, current["sub"])
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/admin/payments")
async def admin_payments(_admin: dict = Depends(get_current_admin)):
    return {
        "payments": await list_payments(),
        "revenue": await payment_revenue_stats(),
    }
