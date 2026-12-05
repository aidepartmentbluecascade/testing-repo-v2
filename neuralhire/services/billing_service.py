"""
NeuralHire — Billing / Payment Service
Stripe Checkout (test/live) with demo-card fallback if Stripe is unavailable.
"""
from datetime import datetime
from bson import ObjectId

import stripe

from ..config import settings
from ..database import get_db
from ..services.auth_service import PLAN_LIMITS
from ..services.admin_service import PLAN_PRICES_USD, VALID_PLANS


def _stripe_enabled() -> bool:
    return bool((settings.stripe_secret_key or "").strip())


def _configure_stripe() -> None:
    stripe.api_key = (settings.stripe_secret_key or "").strip()


def _serialize_payment(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "company_id": doc.get("company_id"),
        "company_name": doc.get("company_name"),
        "email": doc.get("email"),
        "plan": doc.get("plan"),
        "amount_usd": doc.get("amount_usd"),
        "currency": doc.get("currency") or "usd",
        "status": doc.get("status"),
        "provider": doc.get("provider") or "neuralhire_demo",
        "stripe_session_id": doc.get("stripe_session_id"),
        "created_at": doc.get("created_at").isoformat() if hasattr(doc.get("created_at"), "isoformat") else doc.get("created_at"),
        "paid_at": doc.get("paid_at").isoformat() if hasattr(doc.get("paid_at"), "isoformat") else doc.get("paid_at"),
    }


async def _mark_paid_and_upgrade(payment_oid: ObjectId, company_id: str, plan: str, extra: dict | None = None) -> dict:
    db = get_db()
    now = datetime.utcnow()
    await db.companies.update_one(
        {"_id": ObjectId(company_id)},
        {
            "$set": {
                "plan": plan,
                "monthly_limit": PLAN_LIMITS[plan],
                "updated_at": now,
            }
        },
    )
    patch = {
        "status": "paid",
        "paid_at": now,
        "updated_at": now,
    }
    if extra:
        patch.update(extra)
    await db.payments.update_one({"_id": payment_oid}, {"$set": patch})
    updated = await db.payments.find_one({"_id": payment_oid})
    return {
        "success": True,
        "payment": _serialize_payment(updated),
        "plan": plan,
        "monthly_limit": PLAN_LIMITS[plan],
        "message": f"Payment successful. Plan upgraded to {plan}.",
    }


async def create_checkout_session(company_id: str, plan: str) -> dict:
    plan = (plan or "").lower().strip()
    if plan not in VALID_PLANS:
        raise ValueError("Invalid plan")
    if plan == "starter":
        raise ValueError("Starter is free — no payment required")

    db = get_db()
    company = await db.companies.find_one({"_id": ObjectId(company_id)})
    if not company:
        raise ValueError("Company not found")
    if not company.get("is_active", True):
        raise ValueError("Account is suspended")

    amount = PLAN_PRICES_USD.get(plan, 0)
    now = datetime.utcnow()
    provider = "stripe" if _stripe_enabled() else "neuralhire_demo"
    doc = {
        "company_id": company_id,
        "company_name": company.get("company_name"),
        "email": company.get("email"),
        "plan": plan,
        "amount_usd": amount,
        "currency": "usd",
        "status": "pending",
        "provider": provider,
        "created_at": now,
        "updated_at": now,
        "paid_at": None,
    }
    result = await db.payments.insert_one(doc)
    payment_id = str(result.inserted_id)
    base = settings.base_url.rstrip("/")

    if provider == "stripe":
        _configure_stripe()
        try:
            session = stripe.checkout.Session.create(
                mode="payment",
                customer_email=company.get("email"),
                line_items=[{
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": int(amount * 100),
                        "product_data": {
                            "name": f"NeuralHire {plan.capitalize()} plan",
                            "description": f"Monthly plan upgrade ({PLAN_LIMITS[plan]} interviews)",
                        },
                    },
                    "quantity": 1,
                }],
                success_url=f"{base}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}",
                cancel_url=f"{base}/dashboard?billing=cancel",
                metadata={
                    "payment_id": payment_id,
                    "company_id": company_id,
                    "plan": plan,
                },
            )
            await db.payments.update_one(
                {"_id": result.inserted_id},
                {"$set": {"stripe_session_id": session.id, "updated_at": datetime.utcnow()}},
            )
            return {
                "payment_id": payment_id,
                "checkout_url": session.url,
                "plan": plan,
                "amount_usd": amount,
                "provider": "stripe",
                "test_card": "4242 4242 4242 4242",
            }
        except Exception as e:
            # Fall back to local demo checkout if Stripe call fails
            print(f"[WARN] Stripe checkout failed, using demo checkout: {e}")
            await db.payments.update_one(
                {"_id": result.inserted_id},
                {"$set": {"provider": "neuralhire_demo", "updated_at": datetime.utcnow()}},
            )
            provider = "neuralhire_demo"

    checkout_url = f"{base}/checkout?payment_id={payment_id}"
    return {
        "payment_id": payment_id,
        "checkout_url": checkout_url,
        "plan": plan,
        "amount_usd": amount,
        "provider": provider,
        "test_card": "4242 4242 4242 4242",
    }


async def get_payment(payment_id: str) -> dict | None:
    db = get_db()
    try:
        doc = await db.payments.find_one({"_id": ObjectId(payment_id)})
    except Exception:
        return None
    return _serialize_payment(doc) if doc else None


async def confirm_stripe_session(session_id: str, company_id: str) -> dict:
    if not _stripe_enabled():
        raise ValueError("Stripe is not configured")
    _configure_stripe()
    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except Exception as e:
        raise ValueError(f"Could not verify Stripe session: {e}") from e

    # Stripe objects are not plain dicts — use attributes / to_dict()
    data = session.to_dict() if hasattr(session, "to_dict") else dict(session)
    meta = data.get("metadata") or {}
    payment_id = meta.get("payment_id")
    meta_company = meta.get("company_id")
    plan = (meta.get("plan") or "").lower()
    payment_status = data.get("payment_status")
    session_status = data.get("status")

    if not payment_id or meta_company != company_id:
        raise ValueError("Stripe session does not match this company")
    if payment_status not in ("paid", "no_payment_required") and session_status != "complete":
        raise ValueError("Payment not completed yet")

    db = get_db()
    try:
        oid = ObjectId(payment_id)
    except Exception as e:
        raise ValueError("Invalid payment id on Stripe session") from e

    doc = await db.payments.find_one({"_id": oid})
    if not doc:
        raise ValueError("Payment not found")
    if doc.get("company_id") != company_id:
        raise ValueError("Payment does not belong to this company")
    if doc.get("status") == "paid":
        return {
            "success": True,
            "already_paid": True,
            "payment": _serialize_payment(doc),
            "plan": doc.get("plan") or plan,
            "message": f"Already upgraded to {doc.get('plan') or plan}.",
        }

    plan = plan or doc.get("plan")
    return await _mark_paid_and_upgrade(
        oid,
        company_id,
        plan,
        extra={
            "provider": "stripe",
            "stripe_session_id": session_id,
            "stripe_payment_intent": data.get("payment_intent"),
        },
    )


async def confirm_demo_payment(
    payment_id: str,
    company_id: str,
    card_number: str,
    card_name: str = "",
    exp_month: str = "",
    exp_year: str = "",
    cvc: str = "",
) -> dict:
    """
    Demo gateway fallback: accept Visa test number 4242...
    """
    db = get_db()
    try:
        oid = ObjectId(payment_id)
    except Exception as e:
        raise ValueError("Invalid payment id") from e

    doc = await db.payments.find_one({"_id": oid})
    if not doc:
        raise ValueError("Payment not found")
    if doc.get("company_id") != company_id:
        raise ValueError("Payment does not belong to this company")
    if doc.get("status") == "paid":
        company = await db.companies.find_one({"_id": ObjectId(company_id)})
        return {
            "success": True,
            "already_paid": True,
            "payment": _serialize_payment(doc),
            "plan": (company or {}).get("plan"),
        }

    digits = "".join(ch for ch in (card_number or "") if ch.isdigit())
    if len(digits) < 13 or len(digits) > 19:
        raise ValueError("Enter a valid card number")
    if not (cvc or "").strip().isdigit() or not (3 <= len((cvc or "").strip()) <= 4):
        raise ValueError("Enter a valid CVC")
    if not (card_name or "").strip():
        raise ValueError("Cardholder name is required")

    now = datetime.utcnow()
    if not digits.startswith("4242"):
        await db.payments.update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": "failed",
                    "failure_reason": "Card declined (demo). Use 4242 4242 4242 4242",
                    "updated_at": now,
                }
            },
        )
        raise ValueError("Card declined. For demo use test card 4242 4242 4242 4242")

    return await _mark_paid_and_upgrade(
        oid,
        company_id,
        doc["plan"],
        extra={"card_last4": digits[-4:], "card_brand": "visa_test", "provider": "neuralhire_demo"},
    )


async def list_payments(limit: int = 100) -> list[dict]:
    db = get_db()
    docs = await db.payments.find({}).sort("created_at", -1).to_list(limit)
    return [_serialize_payment(d) for d in docs]


async def payment_revenue_stats() -> dict:
    db = get_db()
    paid = await db.payments.find({"status": "paid"}).to_list(5000)
    total = sum(float(p.get("amount_usd") or 0) for p in paid)
    return {
        "paid_payments": len(paid),
        "collected_usd": round(total, 2),
        "recent": [_serialize_payment(p) for p in paid[:10]],
    }
