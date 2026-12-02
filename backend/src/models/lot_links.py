from uuid import uuid4


SUMMARY = "id, left_lot, right_lot, created_at"


def normalize_pair(left_lot, right_lot):
    """Merge records are undirected, so keep one canonical ordered row."""
    if left_lot == right_lot:
        raise ValueError("A lot cannot be merged with itself.")
    return tuple(sorted((left_lot, right_lot)))


def add_link(conn, left_lot, right_lot, actor_id):
    left_lot, right_lot = normalize_pair(left_lot, right_lot)
    created = conn.execute(
        f"""INSERT INTO lot_links(id,left_lot,right_lot,created_by)
        VALUES (%s,%s,%s,%s) ON CONFLICT(left_lot,right_lot) DO NOTHING RETURNING {SUMMARY}""",
        (uuid4(), left_lot, right_lot, actor_id),
    ).fetchone()
    if created is not None:
        return created, True
    existing = conn.execute(
        f"SELECT {SUMMARY} FROM lot_links WHERE left_lot=%s AND right_lot=%s",
        (left_lot, right_lot),
    ).fetchone()
    return existing, False


def list_links(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM lot_links ORDER BY created_at,id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def all_pairs(conn):
    return conn.execute("SELECT left_lot, right_lot FROM lot_links ORDER BY id").fetchall()
