"""
Settings endpoints -- /settings/maintainx-key, /settings/status

The API key is encrypted before storage and NEVER returned to the frontend.
Frontend only ever receives {"connected": true/false}.

Multi-tenant: API key belongs to a LOCATION, not a user.
Frontend sends location_id to specify which location to configure.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from .access import current_user as _current_user_id, resolve_location as _resolve_location
from .ratelimit import limiter

from .auth import (
    decode_token,
    save_location_api_key,
    delete_location_api_key,
    location_has_api_key,
    user_can_access_location,
    get_user_locations,
    get_user_role_in_org,
)
from .adapter_maintainx import sync as mx_sync, mark_implemented_suggestions
from .adapter_faciliworks import (
    sync as fw_sync,
    mark_implemented_suggestions as fw_mark_implemented,
    get_credentials as fw_get_credentials,
    push_pm_as_work_order,
)
from .neon import get_conn
from .api_alerts import evaluate_alerts
from .safe_url import CredentialError, check_url

router = APIRouter(prefix="/settings", tags=["Settings"])
bearer = HTTPBearer()


def run_pipeline(**kwargs):
    from .pipeline import run_pipeline as run  # pulls in pandas, so load on first sync
    return run(**kwargs)


def _require_not_viewer(user_id: int, loc_id: int):
    """Raise 403 if the user is a viewer."""
    locs = get_user_locations(user_id)
    for loc in locs:
        if loc["id"] == loc_id:
            role = get_user_role_in_org(user_id, loc["org_id"])
            if role == "viewer":
                raise HTTPException(403, "Viewers cannot modify settings")
            return


class ApiKeyRequest(BaseModel):
    api_key: str
    location_id: int = None


# -- Status endpoint ----------------------------------------------------------

@router.get("/status")
def settings_status(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    """Return connection status for a location. Used by frontend to show empty state."""
    loc_id = _resolve_location(user_id, location_id)
    return {
        "has_api_key": location_has_api_key(loc_id),
        "location_id": loc_id,
    }


# -- API key CRUD -------------------------------------------------------------

@router.post("/maintainx-key")
def save_key(body: ApiKeyRequest, user_id: int = Depends(_current_user_id)):
    if not body.api_key.strip():
        raise HTTPException(400, "API key cannot be empty")
    loc_id = _resolve_location(user_id, body.location_id)
    _require_not_viewer(user_id, loc_id)
    save_location_api_key(loc_id, body.api_key.strip())
    return {"connected": True, "location_id": loc_id}


@router.get("/maintainx-key")
def key_status(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    return {"connected": location_has_api_key(loc_id), "location_id": loc_id}


@router.delete("/maintainx-key")
def remove_key(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    _require_not_viewer(user_id, loc_id)
    delete_location_api_key(loc_id)
    return {"connected": False, "location_id": loc_id}


@router.post("/maintainx-sync")
@limiter.limit("5/minute")
def trigger_sync(
    request: Request,
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    _require_not_viewer(user_id, loc_id)
    if not location_has_api_key(loc_id):
        raise HTTPException(400, "No MaintainX API key stored for this location")
    inserted, updated = mx_sync(location_id=loc_id)
    pipeline_result = run_pipeline(verbose=False, location_id=loc_id)
    implemented = mark_implemented_suggestions(location_id=loc_id)
    alerts = evaluate_alerts(loc_id)
    return {
        "inserted": inserted,
        "updated": updated,
        "location_id": loc_id,
        "predictions_stored": pipeline_result.get("predictions_stored", 0),
        "insights_stored": pipeline_result.get("insights_stored", 0),
        "implemented": implemented,
        "alerts_triggered": len(alerts),
    }


# -- FaciliWorks endpoints -----------------------------------------------------

class PushWORequest(BaseModel):
    suggestion_id: int
    location_id: int = None


class FaciliWorksKeyRequest(BaseModel):
    base_url: str
    api_key: str
    location_id: int = None


@router.post("/faciliworks-push-wo")
def push_wo_to_faciliworks(body: PushWORequest, user_id: int = Depends(_current_user_id)):
    loc_id = _resolve_location(user_id, body.location_id)
    _require_not_viewer(user_id, loc_id)
    if not location_has_api_key(loc_id):
        raise HTTPException(400, "No FaciliWorks credentials stored for this location")

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM pm_optimization_suggestions WHERE id = %s AND location_id = %s",
        (body.suggestion_id, loc_id),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Suggestion not found")

    base_url, api_key = fw_get_credentials(loc_id)

    try:
        wo_id = push_pm_as_work_order(dict(row), base_url, api_key)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"FaciliWorks push failed: {e}")

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE pm_optimization_suggestions SET status = 'implemented' WHERE id = %s",
        (body.suggestion_id,),
    )
    conn.commit()
    conn.close()

    return {"success": True, "wo_id": wo_id, "suggestion_id": body.suggestion_id}


@router.post("/faciliworks-key")
def save_fw_key(body: FaciliWorksKeyRequest, user_id: int = Depends(_current_user_id)):
    if not body.api_key.strip():
        raise HTTPException(400, "API key cannot be empty")
    try:
        check_url(body.base_url.strip())
    except ValueError as e:
        raise HTTPException(400, str(e))
    loc_id = _resolve_location(user_id, body.location_id)
    _require_not_viewer(user_id, loc_id)
    # Store combined as "base_url|||api_key" (encrypted at rest)
    combined = f"{body.base_url.strip()}|||{body.api_key.strip()}"
    save_location_api_key(loc_id, combined)
    return {"connected": True, "location_id": loc_id}


@router.get("/faciliworks-key")
def fw_key_status(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    return {"connected": location_has_api_key(loc_id), "location_id": loc_id}


@router.delete("/faciliworks-key")
def remove_fw_key(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    _require_not_viewer(user_id, loc_id)
    delete_location_api_key(loc_id)
    return {"connected": False, "location_id": loc_id}


@router.post("/faciliworks-sync")
@limiter.limit("5/minute")
def trigger_fw_sync(
    request: Request,
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    _require_not_viewer(user_id, loc_id)
    if not location_has_api_key(loc_id):
        raise HTTPException(400, "No FaciliWorks credentials stored for this location")
    try:
        inserted, updated = fw_sync(location_id=loc_id)
    except CredentialError as e:
        # Only a rejected key is removed; a timeout or outage keeps it
        delete_location_api_key(loc_id)
        raise HTTPException(422, f"{e} Please re-enter your credentials.")
    except Exception as e:
        raise HTTPException(502, f"Sync failed: {e}. Your credentials are saved; try again.")
    pipeline_result = run_pipeline(verbose=False, location_id=loc_id)
    implemented = fw_mark_implemented(location_id=loc_id)
    alerts = evaluate_alerts(loc_id)
    return {
        "inserted": inserted,
        "updated": updated,
        "location_id": loc_id,
        "predictions_stored": pipeline_result.get("predictions_stored", 0),
        "insights_stored": pipeline_result.get("insights_stored", 0),
        "implemented": implemented,
        "alerts_triggered": len(alerts),
    }


@router.get("/demo-sync")
@limiter.limit("6/minute")
def demo_sync(request: Request, location_id: int = Query(None), user_id: int = Depends(_current_user_id)):
    """Run the real sync chain against the mock CMMS and report each step. Saves nothing."""
    _resolve_location(user_id, location_id)
    from .demo_sync import run_demo_sync
    # Our own mock server, over real HTTP on this machine
    return run_demo_sync(f"http://127.0.0.1:{request.scope['server'][1]}/mock-fw")
