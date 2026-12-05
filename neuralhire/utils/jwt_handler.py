"""
NeuralHire — JWT Handler + Auth Dependency
Handles token creation, decoding, and FastAPI dependency injection.
"""
from jose import jwt, JWTError
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from ..config import settings

# ── Bearer token extractor ────────────────────────────────────────────────────
security = HTTPBearer()


def create_access_token(data: dict) -> str:
    """
    Create a signed JWT.
    Payload includes: sub (company_id), email, company_name, plan, exp, iat
    """
    payload = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=settings.jwt_expire_minutes)
    payload.update({
        "exp": expire,
        "iat": datetime.utcnow(),
    })
    return jwt.encode(
        payload,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_token(token: str) -> dict | None:
    """
    Decode and validate a JWT.
    Returns the payload dict on success, None on failure.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        return payload
    except JWTError:
        return None


async def get_current_company(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """
    FastAPI dependency — extracts + validates Bearer JWT from the request.
    Raises 401 if token is invalid or expired.
    Returns decoded payload dict with: sub, email, company_name, plan
    """
    token = credentials.credentials
    payload = decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("role") == "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform admin token cannot access company endpoints",
        )
    return payload


async def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """FastAPI dependency — requires a platform_admin JWT."""
    token = credentials.credentials
    payload = decode_token(token)
    if not payload or payload.get("role") != "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload
