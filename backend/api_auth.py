"""
Demo authentication. There is no signup or login: the public demo gets a
short-lived token so every data route can still check who may see what.
"""
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .auth import create_token, decode_token, get_user_by_email, get_user_locations
from .ratelimit import limiter

DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "support@truesignalapp.com")

router = APIRouter(prefix="/auth", tags=["Auth"])
bearer = HTTPBearer()


def _profile(user: dict) -> dict:
    return {"id": user["id"], "name": user["name"], "email": user["email"],
            "org_id": user.get("org_id"), "locations": get_user_locations(user["id"])}


@router.post("/demo")
@limiter.limit("20/minute")
def demo_login(request: Request):
    """Return a fresh token for the read-only demo account."""
    user = get_user_by_email(DEMO_EMAIL)
    if not user:
        raise HTTPException(503, "Demo account not configured")
    return {"token": create_token(user["id"], user["email"]), "user": _profile(user)}


@router.get("/me")
def me(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(401, "Invalid or expired token")
    user = get_user_by_email(payload["email"])
    if not user:
        raise HTTPException(401, "User not found")
    return _profile(user)
