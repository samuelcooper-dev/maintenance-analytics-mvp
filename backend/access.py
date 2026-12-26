"""
Who is calling, and which location may they see. Every data route depends on this.

The server takes the user from the token and checks access itself; a location_id
in the URL is only a request. The public demo account is read-only.
"""
from typing import Optional

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .api_auth import DEMO_EMAIL
from .auth import decode_token, get_user_locations, user_can_access_location

bearer = HTTPBearer()

# POST routes that only read, so the demo may use them
DEMO_ALLOWED_POSTS = {"/reports/generate"}


def current_user(request: Request,
                 credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> int:
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(401, "Invalid or expired token")
    is_write = request.method not in ("GET", "HEAD", "OPTIONS")
    if is_write and payload.get("email") == DEMO_EMAIL and request.url.path not in DEMO_ALLOWED_POSTS:
        raise HTTPException(403, "The demo is read-only")
    return int(payload["sub"])


def resolve_location(user_id: int, location_id: Optional[int] = None) -> int:
    """Return the requested location if the user may see it, else their first one."""
    if location_id is not None:
        if not user_can_access_location(user_id, location_id):
            raise HTTPException(403, "You do not have access to this location")
        return location_id
    locations = get_user_locations(user_id)
    if not locations:
        raise HTTPException(400, "No locations found for this user")
    return locations[0]["id"]


def current_location(location_id: Optional[int] = Query(None),
                     user_id: int = Depends(current_user)) -> int:
    return resolve_location(user_id, location_id)
