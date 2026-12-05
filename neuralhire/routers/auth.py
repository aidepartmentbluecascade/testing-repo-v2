"""
NeuralHire — Auth Router
Handles company signup, login, and logout.
All routes: /api/v1/auth/*
"""
from fastapi import APIRouter, HTTPException, Request, status
from ..models.company import CompanySignupRequest, CompanyLoginRequest
from ..services.auth_service import signup_company, login_company
from ..utils.rate_limit import client_ip, limiter

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

# Auth limits (failed attempts only for login)
LOGIN_LIMIT = 30
LOGIN_WINDOW = 900
LOGIN_BLOCK = 120
SIGNUP_LIMIT = 10
SIGNUP_WINDOW = 3600
SIGNUP_BLOCK = 600


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(data: CompanySignupRequest, request: Request):
    """
    Company registration.

    - Validates email uniqueness
    - Hashes password → stored in `credentials` collection
    - Generates unique API key → stored in `companies` collection
    - Sends welcome email with credentials + API key

    Returns: company_id, api_key, success message
    """
    ip = client_ip(request)
    key = f"auth:signup:{ip}"
    # Check existing block only; count after real failure
    limiter.check(
        key,
        limit=SIGNUP_LIMIT,
        window_sec=SIGNUP_WINDOW,
        block_sec=SIGNUP_BLOCK,
        detail="Too many signup attempts from this IP.",
        record=False,
    )
    try:
        result = await signup_company(data)
        return {
            "success": True,
            "message": "Account created. Check your email for your credentials and API key.",
            "company_id": result["company_id"],
            "api_key": result["api_key"],
        }
    except ValueError as e:
        limiter.record_hit(
            key,
            limit=SIGNUP_LIMIT,
            window_sec=SIGNUP_WINDOW,
            block_sec=SIGNUP_BLOCK,
            detail="Too many signup attempts from this IP.",
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        print(f"[ERROR] Signup failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Signup failed. Please try again.",
        )


@router.post("/login")
async def login(data: CompanyLoginRequest, request: Request):
    """
    Company login.

    - Verifies email + password against `credentials` collection
    - Returns JWT access token

    Frontend: store token in localStorage as `nh_token`,
    send as `Authorization: Bearer <token>` on all protected requests.
    """
    ip = client_ip(request)
    key = f"auth:login:{ip}"
    # Only enforce existing block; do NOT count DB outages / successful logins
    limiter.check(
        key,
        limit=LOGIN_LIMIT,
        window_sec=LOGIN_WINDOW,
        block_sec=LOGIN_BLOCK,
        detail="Too many login attempts from this IP.",
        record=False,
    )
    try:
        result = await login_company(data.email, data.password)
        return result
    except ValueError as e:
        # Wrong password / unknown user → count toward limit
        limiter.record_hit(
            key,
            limit=LOGIN_LIMIT,
            window_sec=LOGIN_WINDOW,
            block_sec=LOGIN_BLOCK,
            detail="Too many login attempts from this IP.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )
    except RuntimeError as e:
        # DB down — do not punish the user with a rate block
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        )
    except Exception as e:
        print(f"[ERROR] Login failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed. Please try again.",
        )


@router.post("/logout")
async def logout():
    """
    Client-side logout instruction.
    JWT is stateless — just tells the frontend to clear the token.
    """
    return {"success": True, "message": "Logged out successfully"}


@router.post("/clear-rate-limit")
async def clear_rate_limit():
    """Dev helper: clear auth rate-limit blocks (FYP / local only)."""
    limiter.clear("auth:")
    return {"success": True, "message": "Auth rate limits cleared"}
