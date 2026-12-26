"""
Access rules for every route. Reads only: each write tried here must be refused.

Usage: python -m backend.tests.test_access  (needs DATABASE_URL)
"""
import os
import re

os.environ.setdefault("SECRET_KEY", "local-test-only-0123456789012345678901234567")

from fastapi.testclient import TestClient

from backend.api import app
from backend.auth import create_token, get_user_by_email

DEMO_EMAIL = "support@truesignalapp.com"
DEMO_LOCATION = 3
OTHER_LOCATION = 4

PUBLIC = {"/", "/health", "/health/db", "/predictions/", "/predictions/health",
          "/auth/signup", "/auth/verify-email", "/auth/forgot-password", "/auth/reset-password",
          "/auth/login", "/auth/demo", "/invites/validate/{code}", "/support/message"}

LOCATION_READS = ["/work-orders/stats", "/work-orders/recent", "/predictions/failures",
                  "/predictions/failures/high-risk", "/predictions/pm-optimization",
                  "/predictions/pm-optimization/cost-savings", "/predictions/insights",
                  "/predictions/insights/high-impact", "/predictions/summary", "/predictions/dashboard"]

client = TestClient(app)


def routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def call(method, path, headers=None, **params):
    url = re.sub(r"\{[^}]+\}", "0", path)  # no such record, so a missed guard changes nothing
    body = {"json": {"status": "accepted"}} if method in ("POST", "PATCH", "PUT") else {}
    return client.request(method, url, headers=headers, params=params, **body).status_code


def test_access():
    user = get_user_by_email(DEMO_EMAIL)
    demo = {"Authorization": f"Bearer {create_token(user['id'], user['email'])}"}
    failures = []

    def expect(label, got, want):
        if got not in want:
            failures.append(f"{label}: got {got}, want {want}")

    for method, path in routes():
        if path in PUBLIC:
            continue
        expect(f"no token {method} {path}", call(method, path), {401})
        # FastAPI may report a bad body (422) before the handler, which also writes nothing
        if method != "GET" and path != "/reports/generate":
            expect(f"demo write {method} {path}", call(method, path, demo), {403, 422})

    for path in LOCATION_READS:
        expect(f"own location {path}", call("GET", path, demo, location_id=DEMO_LOCATION), {200})
        expect(f"default location {path}", call("GET", path, demo), {200})
        expect(f"other location {path}", call("GET", path, demo, location_id=OTHER_LOCATION), {403})
    for period in ("daily", "weekly", "monthly"):
        expect(f"kpis {period}", call("GET", f"/kpis/{period}", demo), {200})
        expect(f"other location kpis {period}", call("GET", f"/kpis/{period}", demo, location_id=OTHER_LOCATION), {403})

    for fmt in ("pdf", "xlsx"):  # the one POST the demo may use
        r = client.post("/reports/generate", headers=demo, json={
            "sections": ["overview", "pm_suggestions", "insights"], "days": 30, "format": fmt})
        expect(f"report {fmt}", r.status_code, {200})

    assert not failures, "\n".join(failures)


if __name__ == "__main__":
    test_access()
    print("PASS")
