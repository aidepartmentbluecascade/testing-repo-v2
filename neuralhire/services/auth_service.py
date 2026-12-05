"""
NeuralHire — Auth Service
Company signup and login business logic.
"""
from datetime import datetime
from bson import ObjectId
from ..database import get_db
from ..utils.password_handler import hash_password, verify_password
from ..utils.jwt_handler import create_access_token
from ..utils.api_key_generator import generate_api_key
from ..models.company import CompanySignupRequest
from ..config import settings

# Import email service lazily to avoid circular issues
# (email_service imports config which is fine)


# ── Plan limits ────────────────────────────────────────────────────────────────
PLAN_LIMITS = {
    "starter": 50,
    "growth": 500,
    "enterprise": 1000,
}


async def signup_company(data: CompanySignupRequest) -> dict:
    """
    Full company registration flow:
    1. Validate email uniqueness
    2. Generate unique API key
    3. Insert company document
    4. Hash + store password in credentials collection
    5. Send welcome email with credentials + API key
    Returns: {company_id, api_key}
    """
    db = get_db()

    # 1. Check uniqueness
    existing = await db.companies.find_one({"email": data.email})
    if existing:
        raise ValueError("Email already registered")

    # 2. Generate unique API key
    api_key = generate_api_key()
    while await db.companies.find_one({"api_key": api_key}):
        api_key = generate_api_key()

    plan = "starter"

    # 3. Company document
    company_doc = {
        "company_name": data.company_name,
        "email": data.email,
        "industry": data.industry,
        "company_size": data.company_size,
        "country": data.country,
        "website": data.website,
        "plan": plan,
        "api_key": api_key,
        "webhook_url": None,
        "is_verified": False,
        "is_active": True,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "interview_count": 0,
        "monthly_count": 0,
        "monthly_limit": PLAN_LIMITS[plan],
    }
    result = await db.companies.insert_one(company_doc)
    company_id = str(result.inserted_id)

    # 4. Credentials document
    cred_doc = {
        "company_id": company_id,
        "email": data.email,
        "password_hash": hash_password(data.password),
        "created_at": datetime.utcnow(),
        "last_login": None,
        "password_reset_token": None,
        "reset_token_expiry": None,
    }
    await db.credentials.insert_one(cred_doc)

    # 5. Send welcome email  (import here to avoid circular at module level)
    try:
        from ..services.email_service import send_welcome_email
        dashboard_url = f"{settings.base_url}/dashboard"
        await send_welcome_email(
            to_email=data.email,
            company_name=data.company_name,
            login_email=data.email,
            temp_password=data.password,   # displayed once in email only
            api_key=api_key,
            dashboard_url=dashboard_url,
        )
    except Exception as e:
        # Don't fail signup if email fails — log and continue
        print(f"[WARN] Welcome email failed: {e}")

    return {"company_id": company_id, "api_key": api_key}


async def login_company(email: str, password: str) -> dict:
    """
    Company login:
    1. Fetch company + credential by email
    2. Verify bcrypt password
    3. Update last_login timestamp
    4. Return JWT + company metadata
    """
    db = get_db()
    if db is None:
        raise RuntimeError("Database is not connected. Start MongoDB and restart the server.")

    try:
        # 1. Find company
        company = await db.companies.find_one({"email": email})
        if not company:
            raise ValueError("Invalid email or password")

        if not company.get("is_active", True):
            raise ValueError("Account suspended. Contact support.")

        # 2. Find credential
        cred = await db.credentials.find_one({"email": email})
        if not cred:
            raise ValueError("Invalid email or password")

        # 3. Verify password
        if not verify_password(password, cred["password_hash"]):
            raise ValueError("Invalid email or password")

        # 4. Update last_login
        await db.credentials.update_one(
            {"email": email},
            {"$set": {"last_login": datetime.utcnow()}},
        )
    except ValueError:
        raise
    except Exception as e:
        # Surface DB connectivity problems clearly (timeouts, refused connection)
        msg = str(e).lower()
        if "localhost:27017" in msg or "server selection" in msg or "actively refused" in msg:
            raise RuntimeError("Database is not connected. Start MongoDB and try again.") from e
        raise

    # 5. Create JWT
    token_data = {
        "sub": str(company["_id"]),
        "email": company["email"],
        "company_name": company["company_name"],
        "plan": company["plan"],
    }
    token = create_access_token(token_data)

    return {
        "access_token": token,
        "token_type": "bearer",
        "company_id": str(company["_id"]),
        "company_name": company["company_name"],
        "email": company["email"],
    }
