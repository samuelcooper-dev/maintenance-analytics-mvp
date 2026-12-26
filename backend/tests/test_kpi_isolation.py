"""Two locations can hold the same KPI and period without overwriting. Rolled back."""
import os

import psycopg2
from dotenv import load_dotenv

from backend.migrate_kpi_location import TABLES, migrate

load_dotenv()


def test_kpi_isolation():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL lock_timeout = '10s'")
        migrate(cur)
        migrate(cur)  # safe to run twice
        for table, period in TABLES.items():
            value = "2099-01-01" if period == "period_date" else "2099-01"
            for location, number in ((3, 0.1), (4, 0.9)):
                cur.execute(f"INSERT INTO {table} (location_id, {period}, kpi_name, raw_value, "
                            "distortion_flag) VALUES (%s, %s, 'test', %s, false)", (location, value, number))
            cur.execute(f"SELECT count(*) FROM {table} WHERE kpi_name = 'test'")
            assert cur.fetchone()[0] == 2, table
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    test_kpi_isolation()
    print("PASS")
