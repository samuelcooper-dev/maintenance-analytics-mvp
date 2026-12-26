"""
One-off migration: work order IDs are unique per location, not across customers.
Safe to run twice. Usage: python -m backend.migrate_work_order_key
"""
import os

import psycopg2
from dotenv import load_dotenv


def migrate(cur):
    cur.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conrelid = 'work_orders'::regclass AND contype = 'p'")
    if "location_id" in cur.fetchone()[0]:
        return
    cur.execute("ALTER TABLE work_orders DROP CONSTRAINT work_orders_pkey")
    cur.execute("ALTER TABLE work_orders ADD PRIMARY KEY (location_id, work_order_id)")


if __name__ == "__main__":
    load_dotenv()
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            migrate(cur)
    finally:
        conn.close()
