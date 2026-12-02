from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = "id, label, run_id, holdout_coupon_count, is_current, created_at"


def register(conn, label, run_id, fit_lots, holdout_table, actor_id):
    return conn.execute(
        f"""INSERT INTO model_versions
        (id,label,run_id,fit_lots,holdout_table,holdout_coupon_count,is_current,created_by)
        VALUES (%s,%s,%s,%s,%s,%s,false,%s) RETURNING {SUMMARY}""",
        (uuid4(), label, run_id, Jsonb(fit_lots), Jsonb(holdout_table), len(holdout_table), actor_id),
    ).fetchone()


def by_label(conn, label):
    return conn.execute("SELECT * FROM model_versions WHERE label=%s", (label,)).fetchone()


def by_id(conn, version_id):
    return conn.execute("SELECT * FROM model_versions WHERE id=%s", (version_id,)).fetchone()


def current(conn):
    return conn.execute("SELECT * FROM model_versions WHERE is_current").fetchone()


def list_versions(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM model_versions ORDER BY created_at,id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def promote(conn, version_id):
    """Atomically move the single current-pointer; returns the new current row."""
    conn.execute("UPDATE model_versions SET is_current=false WHERE is_current")
    conn.execute("UPDATE model_versions SET is_current=true WHERE id=%s", (version_id,))
    return by_id(conn, version_id)
