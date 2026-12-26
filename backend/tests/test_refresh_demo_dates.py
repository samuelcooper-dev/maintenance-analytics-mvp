"""Runs the refresh against DATABASE_URL and rolls it back. Nothing is committed."""
import os
from datetime import date, timedelta

import psycopg2
from dotenv import load_dotenv

from backend.migrate_kpi_location import migrate
from backend.refresh_demo_dates import DATED_TABLES, DEMO_LOCATION_ID, refresh

load_dotenv()


def snapshot(cur):
    """Row counts, plus every date expressed as an offset from the latest activity."""
    cur.execute("SELECT GREATEST(MAX(creation_date), MAX(completion_date)) "
                "FROM work_orders WHERE location_id = %s", (DEMO_LOCATION_ID,))
    anchor = cur.fetchone()[0]
    sources = {"work_orders": "creation_date, completion_date, due_date, scheduled_start, start_date",
               **DATED_TABLES}
    offsets = {}
    for table, columns in sources.items():
        cur.execute(f"SELECT {columns} FROM {table} WHERE location_id = %s", (DEMO_LOCATION_ID,))
        rows = [tuple(None if v is None else (v - anchor).days for v in row) for row in cur.fetchall()]
        offsets[table] = sorted(rows, key=repr)  # repr: empty dates cannot be compared
    return anchor, offsets


def test_refresh():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL lock_timeout = '10s'")
        migrate(cur)  # no-op once applied
        _, before = snapshot(cur)
        # Run at several future dates, including gaps that match existing date gaps
        today = date.today()
        for extra in (0, 1, 2, 4, 6, 7, 14):
            day = today + timedelta(days=extra)
            refresh(cur, day)
            anchor, after = snapshot(cur)
            assert anchor == day, "latest activity is not on the run date"
            assert after == before, "row counts or gaps between dates changed"
        again = refresh(cur, day)
        assert again["shift_days"] == 0 and again["daily_kpis"] == 0, "second run changed data"
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    test_refresh()
    print("PASS")
