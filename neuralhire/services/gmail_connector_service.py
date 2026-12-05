"""
NeuralHire — Gmail Connector
Stores hiring-inbox credentials and verifies Gmail App Password via IMAP.
"""
import asyncio
import imaplib
from datetime import datetime
from bson import ObjectId
from ..database import get_db


async def save_gmail_credentials(company_id: str, display_name: str, email: str, app_password: str) -> dict:
    db = get_db()
    clean_password = (app_password or "").replace(" ", "")
    doc = {
        "gmail_name": (display_name or "").strip(),
        "gmail_email": (email or "").strip().lower(),
        "gmail_app_password": clean_password,
        "gmail_connected": False,
        "gmail_last_checked_at": None,
        "gmail_last_error": None,
        "updated_at": datetime.utcnow(),
    }
    await db.companies.update_one({"_id": ObjectId(company_id)}, {"$set": doc})
    return await test_gmail_connection(company_id)


def _imap_login(email: str, app_password: str) -> dict:
    """Blocking IMAP login used inside a worker thread."""
    client = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        client.login(email, app_password)
        typ, data = client.select("INBOX", readonly=True)
        if typ != "OK":
            raise RuntimeError("Could not open INBOX")
        # data[0] is message count bytes
        count = int(data[0]) if data and data[0] else 0
        typ2, unseen = client.search(None, "UNSEEN")
        unread = len(unseen[0].split()) if typ2 == "OK" and unseen and unseen[0] else 0
        client.logout()
        return {"ok": True, "inbox_count": count, "unread": unread}
    except imaplib.IMAP4.error as e:
        try:
            client.logout()
        except Exception:
            pass
        raise RuntimeError(str(e) or "IMAP authentication failed") from e


async def test_gmail_connection(company_id: str) -> dict:
    db = get_db()
    company = await db.companies.find_one({"_id": ObjectId(company_id)})
    if not company:
        raise ValueError("Company not found")

    email = (company.get("gmail_email") or "").strip()
    password = (company.get("gmail_app_password") or "").replace(" ", "")
    if not email or not password:
        raise ValueError("Gmail email and app password are required")

    try:
        result = await asyncio.to_thread(_imap_login, email, password)
        await db.companies.update_one(
            {"_id": ObjectId(company_id)},
            {
                "$set": {
                    "gmail_connected": True,
                    "gmail_last_checked_at": datetime.utcnow(),
                    "gmail_last_error": None,
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        return {
            "success": True,
            "connected": True,
            "gmail_name": company.get("gmail_name") or "",
            "gmail_email": email,
            "inbox_count": result["inbox_count"],
            "unread": result["unread"],
            "message": f"Connected to {email}. Inbox has {result['inbox_count']} messages ({result['unread']} unread).",
        }
    except Exception as e:
        await db.companies.update_one(
            {"_id": ObjectId(company_id)},
            {
                "$set": {
                    "gmail_connected": False,
                    "gmail_last_checked_at": datetime.utcnow(),
                    "gmail_last_error": str(e),
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        return {
            "success": False,
            "connected": False,
            "gmail_name": company.get("gmail_name") or "",
            "gmail_email": email,
            "message": f"Gmail check failed: {e}",
        }


async def get_gmail_status(company_id: str) -> dict:
    db = get_db()
    company = await db.companies.find_one({"_id": ObjectId(company_id)})
    if not company:
        raise ValueError("Company not found")
    return {
        "gmail_name": company.get("gmail_name") or "",
        "gmail_email": company.get("gmail_email") or "",
        "connected": bool(company.get("gmail_connected")),
        "has_password": bool(company.get("gmail_app_password")),
        "last_checked_at": company.get("gmail_last_checked_at").isoformat()
        if company.get("gmail_last_checked_at") else None,
        "last_error": company.get("gmail_last_error"),
    }
