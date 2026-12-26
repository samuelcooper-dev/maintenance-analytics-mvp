"""
Roll the demo location's dates forward so the app always shows fresh data.

One transaction, run directly against the database by GitHub Actions
(.github/workflows/refresh-demo-dates.yml). Any error rolls everything back
and exits non-zero.

It does not recalculate anything: every date moves by the same amount, so the
ages between events stay the same.

Usage: python -m backend.refresh_demo_dates
"""
import os
from datetime import date

import psycopg2
from dotenv import load_dotenv

DEMO_LOCATION_ID = int(os.environ.get("DEMO_LOCATION_ID", "3"))

# Larger than any real date span, so shifted rows never collide with unshifted ones
PARK_DAYS = 100000

# KPI table -> (period column, strftime format used by kpi_storage)
KPI_PERIODS = {
    "daily_kpis": ("period_date", "%Y-%m-%d"),
    "weekly_kpis": ("period_week", "%Y-%W"),
    "monthly_kpis": ("period_month", "%Y-%m"),
}

WORK_ORDER_DATES = ["creation_date", "scheduled_start", "start_date", "completion_date", "due_date"]

DATED_TABLES = {
    "asset_failure_predictions": "prediction_date",
    "pm_optimization_suggestions": "suggestion_date",
    "maintenance_insights": "insight_date",
}


def _shift(cur, table, columns, days):
    sets = ", ".join(f"{c} = {c} + make_interval(days => %(days)s)" for c in columns)
    cur.execute(f"UPDATE {table} SET {sets} WHERE location_id = %(loc)s",
                {"days": days, "loc": DEMO_LOCATION_ID})
    return cur.rowcount


def refresh(cur, today: date) -> dict:
    """Apply the refresh on an open cursor. The caller commits or rolls back."""
    # Anchor on actual activity. due_date is excluded because it can be in the future.
    cur.execute("SELECT GREATEST(MAX(creation_date), MAX(completion_date)) "
                "FROM work_orders WHERE location_id = %s", (DEMO_LOCATION_ID,))
    latest = cur.fetchone()[0]
    if latest is None:
        raise RuntimeError(f"no work orders for demo location {DEMO_LOCATION_ID}")

    days = (today - latest).days
    result = {"shift_days": max(days, 0)}

    if days > 0:
        result["work_orders"] = _shift(cur, "work_orders", WORK_ORDER_DATES, days)
        for table, column in DATED_TABLES.items():
            # Two steps: the unique key on (asset_id, prediction_date, location_id)
            # is checked row by row, so a single shift can collide with itself.
            _shift(cur, table, [column], PARK_DAYS)
            result[table] = _shift(cur, table, [column], days - PARK_DAYS)

    # Copy the latest value of each KPI into the current period
    for table, (column, fmt) in KPI_PERIODS.items():
        cur.execute(f"""
            INSERT INTO {table}
                (location_id, {column}, kpi_name, raw_value, truesignal_value, distortion_flag, explanation_text)
            SELECT DISTINCT ON (kpi_name)
                location_id, %s, kpi_name, raw_value, truesignal_value, distortion_flag, explanation_text
            FROM {table}
            WHERE location_id = %s
            ORDER BY kpi_name, {column} DESC
            ON CONFLICT (location_id, {column}, kpi_name) DO NOTHING
        """, (today.strftime(fmt), DEMO_LOCATION_ID))
        result[table] = cur.rowcount

    return result


def main():
    load_dotenv()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:  # commits on success, rolls back on error
            cur.execute("SET LOCAL lock_timeout = '10s'")
            print(refresh(cur, date.today()))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
