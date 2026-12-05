"""
NeuralHire — Platform Admin Service
Operator console over all registered companies (not company-user dashboard).
"""
from datetime import datetime
from bson import ObjectId

from ..config import settings
from ..database import get_db
from ..services.auth_service import PLAN_LIMITS
from ..utils.jwt_handler import create_access_token


# Monthly list prices used for the revenue board (USD). Enterprise uses a floor estimate.
PLAN_PRICES_USD = {
    "starter": 0,
    "growth": 149,
    "enterprise": 499,
}

VALID_PLANS = ("starter", "growth", "enterprise")


def _serialize_company(doc: dict) -> dict:
    plan = (doc.get("plan") or "starter").lower()
    return {
        "id": str(doc["_id"]),
        "company_name": doc.get("company_name") or "—",
        "email": doc.get("email") or "",
        "plan": plan,
        "plan_price_usd": PLAN_PRICES_USD.get(plan, 0),
        "monthly_count": int(doc.get("monthly_count") or 0),
        "monthly_limit": int(doc.get("monthly_limit") or PLAN_LIMITS.get(plan, 50)),
        "interview_count": int(doc.get("interview_count") or 0),
        "is_active": bool(doc.get("is_active", True)),
        "is_verified": bool(doc.get("is_verified", False)),
        "industry": doc.get("industry"),
        "company_size": doc.get("company_size"),
        "country": doc.get("country"),
        "created_at": doc.get("created_at").isoformat() if hasattr(doc.get("created_at"), "isoformat") else doc.get("created_at"),
        "updated_at": doc.get("updated_at").isoformat() if hasattr(doc.get("updated_at"), "isoformat") else doc.get("updated_at"),
    }


async def login_admin(email: str, password: str) -> dict:
    expected_email = (settings.admin_email or "").strip().lower()
    expected_password = settings.admin_password or ""
    if not expected_email or not expected_password:
        raise ValueError("Admin credentials are not configured")
    if email.strip().lower() != expected_email or password != expected_password:
        raise ValueError("Invalid admin email or password")

    token = create_access_token({
        "sub": "platform_admin",
        "email": expected_email,
        "company_name": "NeuralHire Platform",
        "role": "platform_admin",
        "plan": "admin",
    })
    return {
        "access_token": token,
        "token_type": "bearer",
        "email": expected_email,
        "role": "platform_admin",
    }


async def get_platform_stats() -> dict:
    db = get_db()
    companies = await db.companies.find({}).to_list(2000)
    total = len(companies)
    active = sum(1 for c in companies if c.get("is_active", True))
    suspended = total - active

    by_plan = {p: 0 for p in VALID_PLANS}
    mrr = 0
    for c in companies:
        if not c.get("is_active", True):
            continue
        plan = (c.get("plan") or "starter").lower()
        if plan not in by_plan:
            by_plan[plan] = 0
        by_plan[plan] += 1
        mrr += PLAN_PRICES_USD.get(plan, 0)

    interviewees = await db.interviewees.count_documents({})
    paid = await db.payments.find({"status": "paid"}).to_list(5000)
    collected = round(sum(float(p.get("amount_usd") or 0) for p in paid), 2)
    return {
        "total_companies": total,
        "active_companies": active,
        "suspended_companies": suspended,
        "companies_by_plan": by_plan,
        "estimated_mrr_usd": mrr,
        "estimated_arr_usd": mrr * 12,
        "collected_revenue_usd": collected,
        "paid_payments": len(paid),
        "total_interviewees": interviewees,
        "plan_prices_usd": PLAN_PRICES_USD,
        "plan_limits": PLAN_LIMITS,
    }


async def list_companies(search: str | None = None, plan: str | None = None, status_filter: str | None = None) -> list[dict]:
    db = get_db()
    query: dict = {}
    if plan and plan in VALID_PLANS:
        query["plan"] = plan
    if status_filter == "active":
        query["is_active"] = True
    elif status_filter == "suspended":
        query["is_active"] = False

    cursor = db.companies.find(query).sort("created_at", -1)
    docs = await cursor.to_list(2000)
    rows = [_serialize_company(d) for d in docs]
    if search:
        q = search.strip().lower()
        rows = [
            r for r in rows
            if q in (r["company_name"] or "").lower() or q in (r["email"] or "").lower()
        ]
    return rows


async def set_company_plan(company_id: str, plan: str) -> dict:
    plan = (plan or "").lower().strip()
    if plan not in VALID_PLANS:
        raise ValueError("Invalid plan. Use starter, growth, or enterprise.")
    db = get_db()
    try:
        oid = ObjectId(company_id)
    except Exception as e:
        raise ValueError("Invalid company id") from e

    doc = await db.companies.find_one({"_id": oid})
    if not doc:
        raise ValueError("Company not found")

    await db.companies.update_one(
        {"_id": oid},
        {
            "$set": {
                "plan": plan,
                "monthly_limit": PLAN_LIMITS[plan],
                "updated_at": datetime.utcnow(),
            }
        },
    )
    doc["plan"] = plan
    doc["monthly_limit"] = PLAN_LIMITS[plan]
    return _serialize_company(doc)


async def set_company_active(company_id: str, is_active: bool) -> dict:
    db = get_db()
    try:
        oid = ObjectId(company_id)
    except Exception as e:
        raise ValueError("Invalid company id") from e

    doc = await db.companies.find_one({"_id": oid})
    if not doc:
        raise ValueError("Company not found")

    await db.companies.update_one(
        {"_id": oid},
        {"$set": {"is_active": bool(is_active), "updated_at": datetime.utcnow()}},
    )
    doc["is_active"] = bool(is_active)
    return _serialize_company(doc)


async def remove_company_access(company_id: str) -> dict:
    """
    Hard-remove login access: suspend company + delete credential row.
    Company record is kept for audit / revenue history.
    """
    db = get_db()
    try:
        oid = ObjectId(company_id)
    except Exception as e:
        raise ValueError("Invalid company id") from e

    doc = await db.companies.find_one({"_id": oid})
    if not doc:
        raise ValueError("Company not found")

    await db.companies.update_one(
        {"_id": oid},
        {
            "$set": {
                "is_active": False,
                "access_removed": True,
                "updated_at": datetime.utcnow(),
            }
        },
    )
    await db.credentials.delete_many({"company_id": company_id})
    doc["is_active"] = False
    return _serialize_company(doc)
