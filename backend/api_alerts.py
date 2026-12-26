"""
Alert rules API — /alerts/rules

Saves per-user alert thresholds and fires email alerts after each sync.

Conditions supported:
  any_critical          — any asset reaches CRITICAL risk level
  critical_count        — CRITICAL asset count >= threshold
  high_count            — HIGH asset count >= threshold
  risk_score            — any asset failure_probability >= threshold
  savings_opportunity   — total estimated savings >= threshold
  no_wo_days            — any asset has no WO in last N days
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from .access import current_user as _current_user_id, resolve_location as _resolve_location
from .auth import decode_token, get_user_locations, user_can_access_location
from .neon import get_conn

router = APIRouter(prefix="/alerts", tags=["Alerts"])
bearer = HTTPBearer()


# Latest prediction per asset for one location
LATEST = """(SELECT DISTINCT ON (asset_id) asset_id, risk_level, failure_probability
             FROM asset_failure_predictions WHERE location_id = %(loc)s
             ORDER BY asset_id, prediction_date DESC) latest"""


def _evaluate_condition(rule_key: str, threshold, location_id: int, cur):
    """Return (title, description, severity) if the rule triggers, else None."""
    params = {"loc": location_id}
    if rule_key in ("any_critical", "critical_count", "high_count"):
        levels = ["CRITICAL", "HIGH"] if rule_key == "high_count" else ["CRITICAL"]
        cur.execute(f"SELECT asset_id FROM {LATEST} WHERE risk_level = ANY(%(levels)s) ORDER BY asset_id",
                    {**params, "levels": levels})
        ids = [r["asset_id"] for r in cur.fetchall()]
        needed = 1 if rule_key == "any_critical" else int(threshold or (1 if rule_key == "critical_count" else 5))
        if len(ids) < needed:
            return None
        label = "HIGH or CRITICAL" if rule_key == "high_count" else "CRITICAL"
        return (f"{len(ids)} {label} assets", f"At {label} risk: {', '.join(ids[:5])}",
                "high" if rule_key == "high_count" else "critical")
    if rule_key == "risk_score":
        limit = float(threshold or 0.7)
        cur.execute(f"SELECT asset_id, failure_probability FROM {LATEST} "
                    "WHERE failure_probability >= %(limit)s ORDER BY failure_probability DESC LIMIT 1",
                    {**params, "limit": limit})
        top = cur.fetchone()
        return top and (f"High risk score: {top['asset_id']}",
                        f"{top['asset_id']} scores {top['failure_probability']:.0%}, above {limit:.0%}", "high")
    if rule_key == "savings_opportunity":
        limit = float(threshold or 10000)
        cur.execute("SELECT COALESCE(SUM(estimated_cost_savings), 0) AS total FROM pm_optimization_suggestions "
                    "WHERE status = 'pending' AND location_id = %(loc)s", params)
        total = cur.fetchone()["total"]
        if total < limit:
            return None
        return (f"${total:,.0f} savings opportunity", f"Pending PM changes exceed ${limit:,.0f}", "medium")
    if rule_key == "no_wo_days":
        days = int(threshold or 90)
        cur.execute(f"""SELECT asset_id FROM {LATEST} WHERE asset_id NOT IN (
                          SELECT asset_id FROM work_orders WHERE location_id = %(loc)s AND asset_id IS NOT NULL
                          AND creation_date >= CURRENT_DATE - %(days)s) LIMIT 5""", {**params, "days": days})
        ids = [r["asset_id"] for r in cur.fetchall()]
        return (f"Assets quiet for {days}+ days", ", ".join(ids), "medium") if ids else None
    return None


def evaluate_alerts(location_id: int) -> list:
    """Which enabled rules would fire right now. Nothing is sent."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT rule_key, threshold FROM alert_rules "
                "WHERE location_id = %s AND enabled = TRUE ORDER BY rule_key", (location_id,))
    triggered = []
    for rule in cur.fetchall():
        hit = _evaluate_condition(rule["rule_key"], rule["threshold"], location_id, cur)
        if hit:
            triggered.append({"rule_key": rule["rule_key"], "title": hit[0],
                              "description": hit[1], "severity": hit[2]})
    conn.close()
    return triggered


# ── Models ────────────────────────────────────────────────────────────────────

class AlertRuleIn(BaseModel):
    rule_key:  str
    threshold: Optional[float] = None
    channel:   str = "Email"
    frequency: str = "Immediately"
    enabled:   bool = True


class AlertRuleBatch(BaseModel):
    rules:       List[AlertRuleIn]
    location_id: Optional[int] = None


# ── CRUD ──────────────────────────────────────────────────────────────────────

@router.get("/rules")
def get_rules(
    location_id: int = Query(None),
    user_id: int = Depends(_current_user_id),
):
    loc_id = _resolve_location(user_id, location_id)
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT rule_key, threshold, channel, frequency, enabled, last_fired_at
        FROM alert_rules
        WHERE user_id = %s AND location_id = %s
        ORDER BY id
        """,
        (user_id, loc_id),
    )
    rows = cur.fetchall()
    conn.close()
    return {
        "location_id": loc_id,
        "rules": [dict(r) for r in rows],
    }


@router.post("/rules")
def save_rules(body: AlertRuleBatch, user_id: int = Depends(_current_user_id)):
    loc_id = _resolve_location(user_id, body.location_id)
    conn = get_conn()
    cur = conn.cursor()
    for rule in body.rules:
        cur.execute(
            """
            INSERT INTO alert_rules (user_id, location_id, rule_key, threshold, channel, frequency, enabled)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id, location_id, rule_key) DO UPDATE SET
                threshold = EXCLUDED.threshold,
                channel   = EXCLUDED.channel,
                frequency = EXCLUDED.frequency,
                enabled   = EXCLUDED.enabled
            """,
            (user_id, loc_id, rule.rule_key, rule.threshold,
             rule.channel, rule.frequency, rule.enabled),
        )
    conn.commit()
    conn.close()
    return {"saved": len(body.rules), "location_id": loc_id}


# ── Alert evaluation engine ───────────────────────────────────────────────────


# ── Manual check endpoint (admin / testing) ───────────────────────────────────


@router.get("/preview")
def preview_alerts(location_id: int = Query(None), user_id: int = Depends(_current_user_id)):
    """What the enabled rules would send today."""
    loc_id = _resolve_location(user_id, location_id)
    return {"location_id": loc_id, "alerts": evaluate_alerts(loc_id), "sent": False}
