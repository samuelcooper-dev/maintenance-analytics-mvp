"""
Auth utilities -- password hashing, JWT, and multi-tenant user/org/location queries.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional, List
import secrets

import psycopg2
from jose import JWTError, jwt

from .encryption import encrypt, decrypt
from .neon import get_conn

# -- Config -------------------------------------------------------------------
SECRET_KEY = os.environ.get("SECRET_KEY", "truesignal-dev-secret-change-in-prod")
ALGORITHM  = "HS256"
TOKEN_EXPIRE_DAYS = 7

# Validate secret key on import (fail fast in production)
if SECRET_KEY == "truesignal-dev-secret-change-in-prod":
    # Check if we're in production (DATABASE_URL contains neon.tech)
    db_url = os.environ.get("DATABASE_URL", "")
    if "neon.tech" in db_url or os.environ.get("RENDER") or os.environ.get("VERCEL"):
        raise RuntimeError(
            "CRITICAL: SECRET_KEY is using default dev value in production! "
            "Set a secure SECRET_KEY environment variable (32+ random characters)."
        )


# -- DB setup -----------------------------------------------------------------

def _get_conn():
    return get_conn()


# -- Password -----------------------------------------------------------------


# -- JWT ----------------------------------------------------------------------

def create_token(user_id: int, email: str) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": datetime.utcnow() + timedelta(days=TOKEN_EXPIRE_DAYS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None

# -- User queries -------------------------------------------------------------

def get_user_by_email(email: str) -> Optional[dict]:
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email = %s", (email,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_locations(user_id: int) -> List[dict]:
    """Return all locations the user has access to."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT l.id, l.org_id, l.name,
               (l.mx_api_key_enc IS NOT NULL) as has_api_key,
               ula.role as access_role,
               o.plan,
               o.trial_ends_at,
               o.extra_seats,
               o.seat_limit
        FROM locations l
        JOIN user_location_access ula ON ula.location_id = l.id
        JOIN orgs o ON o.id = l.org_id
        WHERE ula.user_id = %s
    """, (user_id,))
    rows = cur.fetchall()
    conn.close()
    result = []
    from datetime import timezone
    now = __import__('datetime').datetime.now(timezone.utc)
    for r in rows:
        d = dict(r)
        trial_ends = d.get('trial_ends_at')
        if trial_ends and hasattr(trial_ends, 'tzinfo') and trial_ends.tzinfo is None:
            trial_ends = trial_ends.replace(tzinfo=timezone.utc)
        trial_days_left = max(0, (trial_ends - now).days) if trial_ends else 0
        d['trial_days_left'] = trial_days_left
        d['trial_ends_at'] = trial_ends.isoformat() if trial_ends else None
        result.append(d)
    return result


# -- API key storage (on location, not user) ----------------------------------

def save_location_api_key(location_id: int, plaintext_key: str) -> None:
    """Encrypt and store the location's MaintainX API key."""
    enc, salt, nonce = encrypt(plaintext_key)
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE locations SET mx_api_key_enc=%s, mx_api_key_salt=%s, mx_api_key_nonce=%s WHERE id=%s",
        (enc, salt, nonce, location_id)
    )
    conn.commit()
    conn.close()


def get_location_api_key(location_id: int) -> Optional[str]:
    """Decrypt and return the API key for a location. Server-side only."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT mx_api_key_enc, mx_api_key_salt, mx_api_key_nonce FROM locations WHERE id=%s",
        (location_id,)
    )
    row = cur.fetchone()
    conn.close()
    if not row or row['mx_api_key_enc'] is None:
        return None
    return decrypt(row['mx_api_key_enc'], row['mx_api_key_salt'], row['mx_api_key_nonce'])


def location_has_api_key(location_id: int) -> bool:
    """Check if a location has a stored API key. Safe for frontend."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("SELECT mx_api_key_enc FROM locations WHERE id=%s", (location_id,))
    row = cur.fetchone()
    conn.close()
    return bool(row and row['mx_api_key_enc'] is not None)


def delete_location_api_key(location_id: int) -> None:
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE locations SET mx_api_key_enc=NULL, mx_api_key_salt=NULL, mx_api_key_nonce=NULL WHERE id=%s",
        (location_id,)
    )
    conn.commit()
    conn.close()


def user_can_access_location(user_id: int, location_id: int) -> bool:
    """Check if user has access to a given location."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM user_location_access WHERE user_id=%s AND location_id=%s",
        (user_id, location_id)
    )
    row = cur.fetchone()
    conn.close()
    return row is not None


# -- Backward-compat wrappers -------------------------------------------------


# -- User creation (multi-tenant) ---------------------------------------------


# -- Invite codes & team management ------------------------------------------


def get_user_role_in_org(user_id: int, org_id: int) -> Optional[str]:
    """Return the user's role in the org, or None."""
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT ula.role FROM user_location_access ula
        JOIN locations l ON l.id = ula.location_id
        WHERE ula.user_id = %s AND l.org_id = %s
        LIMIT 1
    """, (user_id, org_id))
    row = cur.fetchone()
    conn.close()
    return row['role'] if row else None


