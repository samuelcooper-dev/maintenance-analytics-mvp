"""
One-off migration: give each KPI table a location_id. Safe to run twice.

Existing rows were shared by everyone and are what the demo has been showing,
so they stay with the demo location. Other locations get their own KPIs
calculated from their own work orders.

Usage: python -m backend.migrate_kpi_location
"""
import os

import psycopg2
from dotenv import load_dotenv

TABLES = {"daily_kpis": "period_date", "weekly_kpis": "period_week", "monthly_kpis": "period_month"}
DEMO_LOCATION_ID = int(os.environ.get("DEMO_LOCATION_ID", "3"))


def migrate(cur):
    for table, period in TABLES.items():
        cur.execute("SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = %s AND column_name = 'location_id'", (table,))
        if cur.fetchone():
            continue
        cur.execute(f"ALTER TABLE {table} ADD COLUMN location_id INTEGER NOT NULL DEFAULT {DEMO_LOCATION_ID}")
        cur.execute(f"ALTER TABLE {table} ALTER COLUMN location_id DROP DEFAULT")
        cur.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_{period}_kpi_name_key")
        cur.execute(f"ALTER TABLE {table} ADD UNIQUE (location_id, {period}, kpi_name)")


def backfill():
    """Calculate KPIs for every location that has work orders but none yet."""
    from .neon import get_db
    from .pipeline import calculate_kpis, categorize_kpis, load_data_from_db, store_kpis

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT location_id FROM work_orders WHERE location_id NOT IN "
                    "(SELECT location_id FROM daily_kpis)")
        missing = [row["location_id"] for row in cur.fetchall()]
    for location_id in missing:
        results = calculate_kpis(load_data_from_db(location_id))
        print(location_id, store_kpis(*categorize_kpis(results), location_id))


if __name__ == "__main__":
    load_dotenv()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            migrate(cur)
    finally:
        conn.close()
    backfill()
