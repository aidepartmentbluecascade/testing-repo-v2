"""
NeuralHire — API Key Service
Primary key on companies.api_key plus optional named keys in companies.api_keys[].
"""
from datetime import datetime, timedelta
from bson import ObjectId
from ..database import get_db
from ..utils.api_key_generator import generate_api_key


def _mask(key: str) -> str:
    if not key or len(key) < 12:
        return "—"
    return key[:10] + "............" + key[-4:]


async def regenerate_company_api_key(company_id: str) -> str:
    db = get_db()
    new_key = generate_api_key()
    while await db.companies.find_one({"api_key": new_key}):
        new_key = generate_api_key()

    await db.companies.update_one(
        {"_id": ObjectId(company_id)},
        {"$set": {"api_key": new_key, "updated_at": datetime.utcnow()}},
    )
    return new_key


async def validate_api_key(api_key: str) -> dict | None:
    """Resolve company by primary key or any named key that is not expired."""
    db = get_db()
    company = await db.companies.find_one({"api_key": api_key, "is_active": True})
    if company:
        return company

    company = await db.companies.find_one(
        {
            "is_active": True,
            "api_keys.key": api_key,
        }
    )
    if not company:
        return None

    for entry in company.get("api_keys") or []:
        if entry.get("key") != api_key:
            continue
        if entry.get("revoked"):
            return None
        expires = entry.get("expires_at")
        if expires and expires < datetime.utcnow():
            return None
        return company
    return None


async def list_company_api_keys(company_id: str) -> list[dict]:
    db = get_db()
    company = await db.companies.find_one({"_id": ObjectId(company_id)})
    if not company:
        return []

    keys = []
    created = company.get("created_at") or datetime.utcnow()
    primary = company.get("api_key") or ""
    keys.append({
        "id": "primary",
        "name": "Production",
        "key": primary,
        "masked": _mask(primary),
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
        "expires_at": None,
        "status": "live",
        "is_primary": True,
    })

    for entry in company.get("api_keys") or []:
        if entry.get("revoked"):
            continue
        expires = entry.get("expires_at")
        status = "live"
        if expires and expires < datetime.utcnow():
            status = "expired"
        keys.append({
            "id": entry.get("id"),
            "name": entry.get("name") or "Untitled",
            "key": entry.get("key") or "",
            "masked": _mask(entry.get("key") or ""),
            "created_at": entry.get("created_at").isoformat() if entry.get("created_at") else None,
            "expires_at": expires.isoformat() if expires else None,
            "status": status,
            "is_primary": False,
        })
    return keys


async def create_named_api_key(company_id: str, name: str, expires_in_days: int | None = 90) -> dict:
    db = get_db()
    new_key = generate_api_key()
    while await db.companies.find_one({"$or": [{"api_key": new_key}, {"api_keys.key": new_key}]}):
        new_key = generate_api_key()

    now = datetime.utcnow()
    entry = {
        "id": secrets_id(),
        "name": (name or "API Key").strip()[:80],
        "key": new_key,
        "created_at": now,
        "expires_at": (now + timedelta(days=int(expires_in_days))) if expires_in_days else None,
        "revoked": False,
    }
    await db.companies.update_one(
        {"_id": ObjectId(company_id)},
        {"$push": {"api_keys": entry}, "$set": {"updated_at": now}},
    )
    return {
        "id": entry["id"],
        "name": entry["name"],
        "key": new_key,
        "masked": _mask(new_key),
        "created_at": now.isoformat(),
        "expires_at": entry["expires_at"].isoformat() if entry["expires_at"] else None,
        "status": "live",
        "is_primary": False,
    }


async def revoke_named_api_key(company_id: str, key_id: str) -> bool:
    if key_id == "primary":
        return False
    db = get_db()
    result = await db.companies.update_one(
        {"_id": ObjectId(company_id), "api_keys.id": key_id},
        {"$set": {"api_keys.$.revoked": True, "updated_at": datetime.utcnow()}},
    )
    return result.modified_count > 0


def secrets_id() -> str:
    import secrets
    return secrets.token_hex(8)
