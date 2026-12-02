from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = "id, shift_key, version_id, run_id, capacity, panel_status, created_at"


def place(conn, shift_key, version_id, run_id, capacity, panel_status, snapshot, actor_id):
    created = conn.execute(
        f"""INSERT INTO production_orders
        (id,shift_key,version_id,run_id,capacity,panel_status,snapshot,created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(shift_key) DO NOTHING RETURNING {SUMMARY}""",
        (uuid4(), shift_key, version_id, run_id, capacity, panel_status,
         Jsonb(snapshot), actor_id),
    ).fetchone()
    if created is not None:
        return created, True
    return conn.execute(f"SELECT {SUMMARY} FROM production_orders WHERE shift_key=%s",
                        (shift_key,)).fetchone(), False


def by_shift(conn, shift_key):
    return conn.execute("SELECT * FROM production_orders WHERE shift_key=%s",
                        (shift_key,)).fetchone()


def list_orders(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM production_orders ORDER BY created_at,id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()
