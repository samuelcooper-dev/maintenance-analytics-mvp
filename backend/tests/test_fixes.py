"""Security and calculation fixes. Database checks are rolled back. Usage: python -m backend.tests.test_fixes"""
import os
import urllib.request

import pandas as pd
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

from backend.api_alerts import _evaluate_condition
from backend.calculate_kpis import calculate_emergency_work_percentage, calculate_reactive_work_ratio
from backend.migrate_work_order_key import migrate
from backend.predictive_analytics import calculate_mtbf, suggest_pm_frequency_optimization
from backend.safe_url import check_url, open_url


def rejected(url):
    try:
        check_url(url)
    except ValueError:
        return True
    return False


def test_urls():
    for url in ("http://example.com", "https://127.0.0.1", "https://10.0.0.5", "https://169.254.169.254",
                "https://localhost:8000", "file:///etc/passwd"):
        assert rejected(url), url
    assert not rejected("https://8.8.8.8")
    try:
        open_url(urllib.request.Request("https://192.168.1.1/x"))
        raise AssertionError("private address was opened")
    except ValueError:
        pass


def test_calculations():
    orders = pd.DataFrame({"asset_id": ["a", "a"], "type": ["Corrective"] * 2, "status": ["Completed"] * 2,
                           "priority": ["CRITICAL", "High"], "completion_date": ["2026-01-01"] * 2,
                           "creation_date": ["2026-01-01"] * 2})
    assert calculate_mtbf(orders, "a") == 1.0
    assert calculate_reactive_work_ratio(orders)["raw_value"] == 1.0
    assert calculate_emergency_work_percentage(orders)["raw_value"] == 0.5
    assert suggest_pm_frequency_optimization(1, 0.1, 5, 1.0)[0] >= 1


def test_database():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SET LOCAL lock_timeout = '10s'")
        migrate(conn.cursor())
        migrate(conn.cursor())
        # the same work order ID in two locations must be two rows
        cur.execute("SELECT work_order_id FROM work_orders WHERE location_id = 3 LIMIT 1")
        shared = cur.fetchone()["work_order_id"]
        cur.execute("INSERT INTO work_orders (location_id, work_order_id, asset_id) VALUES (4, %s, 'other') "
                    "ON CONFLICT (location_id, work_order_id) DO UPDATE SET asset_id = EXCLUDED.asset_id", (shared,))
        cur.execute("SELECT count(*) AS n FROM work_orders WHERE work_order_id = %s", (shared,))
        assert cur.fetchone()["n"] == 2
        # alerts only see their own location
        cur.execute("INSERT INTO asset_failure_predictions (asset_id, prediction_date, failure_probability, "
                    "confidence_score, risk_level, recommendation, location_id) "
                    "VALUES ('OTHER-TENANT', CURRENT_DATE, 1, 1, 'CRITICAL', 'x', 4)")
        for rule in ("any_critical", "critical_count", "high_count", "risk_score", "no_wo_days", "savings_opportunity"):
            hit = _evaluate_condition(rule, None, 3, cur)
            assert not hit or "OTHER-TENANT" not in str(hit), rule
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    test_urls()
    test_calculations()
    test_database()
    print("PASS")
