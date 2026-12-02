"""Model-version governance: merge lineage, promotion re-evaluation, shift orders.

Every mutating governance operation takes one transaction-scoped advisory lock.
Lot-merge (拼批) and shift-claim (领单) therefore serialize in a single total
order: whichever commits first is observed by the other, so a merge that lands
before a claim makes that claim use the freshly re-evaluated panel result.
"""
from uuid import UUID

from src.database import pool
from src.domain import panel, versioning
from src.domain.lineage import LotLineage
from src.enums import RunState, Verdict
from src.errors import Problem
from src.models import audit, datasets, lot_links, orders, reviews, runs, versions


# Arbitrary, project-local advisory-lock key for the governance critical section.
GOVERNANCE_LOCK = 812447


def _lineage(conn):
    return LotLineage([(row["left_lot"], row["right_lot"]) for row in lot_links.all_pairs(conn)])


def _approved_run(conn, run_id):
    try:
        run_id = UUID(str(run_id))
    except ValueError:
        raise Problem(422, "run_id_invalid", "Run id must be a UUID.") from None
    run = runs.retrieve(conn, run_id)
    if run is None:
        raise Problem(404, "run_missing", "Run was not found.")
    if run["state"] != RunState.SUCCEEDED:
        raise Problem(409, "run_not_complete", "Only a successful run can back a version.")
    review = reviews.retrieve(conn, run_id)
    if review is None or review["verdict"] != Verdict.APPROVE:
        raise Problem(409, "release_not_approved", "Registering a version requires an approved run.")
    return run


def add_merge(data, actor_id):
    try:
        left_lot, right_lot = lot_links.normalize_pair(data.left_lot, data.right_lot)
    except ValueError as error:
        raise Problem(422, "lot_merge_invalid", str(error)) from None
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        link, created = lot_links.add_link(conn, left_lot, right_lot, actor_id)
        if created:
            audit.record(conn, actor_id, "lot_link.merged", link["id"],
                         {"left_lot": left_lot, "right_lot": right_lot})
    return {**link, "created": created}


def list_merges(limit, offset):
    with pool.connection() as conn:
        return lot_links.list_links(conn, limit, offset)


def lineage_view():
    with pool.connection() as conn:
        groups = _lineage(conn).components()
    return {"components": sorted(sorted(group) for group in groups)}


def register_version(data, actor_id):
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        if versions.by_label(conn, data.label) is not None:
            raise Problem(409, "version_label_conflict", "That model version label already exists.")
        run = _approved_run(conn, data.run_id)
        dataset = datasets.retrieve(conn, run["dataset_id"])
        try:
            payload = versioning.build_version_payload(run, dataset["rows"])
        except ValueError as error:
            raise Problem(409, "version_payload_invalid", str(error)) from None
        item = versions.register(
            conn, data.label, run["id"], payload["fit_lots"], payload["holdout_table"], actor_id,
        )
        audit.record(conn, actor_id, "model_version.registered", item["id"],
                     {"label": data.label, "run_id": str(run["id"])})
    return item


def list_versions(limit, offset):
    with pool.connection() as conn:
        return versions.list_versions(conn, limit, offset)


def current_version():
    with pool.connection() as conn:
        current = versions.current(conn)
    if current is None:
        raise Problem(404, "no_current_version", "No approved model version is serving production.")
    return current


def set_baseline(label, actor_id):
    """Designate the first serving version. Only valid while no current version exists;
    every later change must pass the strict two-MAE promotion rule."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        if versions.current(conn) is not None:
            raise Problem(409, "baseline_exists",
                          "A serving version already exists; use the promote comparison to switch.")
        baseline = versions.by_label(conn, label)
        if baseline is None:
            raise Problem(404, "candidate_missing", "Model version was not found.")
        current = versions.promote(conn, baseline["id"])
        audit.record(conn, actor_id, "model_version.baseline_set", current["id"],
                     {"label": label})
    return current


def _load_for_compare(conn, candidate_label):
    incumbent = versions.current(conn)
    if incumbent is None:
        raise Problem(409, "no_current_version", "Set a current version before comparing candidates.")
    candidate = versions.by_label(conn, candidate_label)
    if candidate is None:
        raise Problem(404, "candidate_missing", "Candidate model version was not found.")
    if candidate["id"] == incumbent["id"]:
        raise Problem(422, "candidate_is_current", "Compare a different version against the current one.")
    return incumbent, candidate


def compare(candidate_label):
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        incumbent, candidate = _load_for_compare(conn, candidate_label)
        result = panel.evaluate_panel(incumbent, candidate, _lineage(conn))
        result.update({"incumbent_label": incumbent["label"], "candidate_label": candidate_label})
    return result


def promote(candidate_label, actor_id):
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        incumbent, candidate = _load_for_compare(conn, candidate_label)
        result = panel.evaluate_panel(incumbent, candidate, _lineage(conn))
        if result["status"] == panel.SUSPENDED:
            raise Problem(409, "panel_suspended",
                          "Hold-out panel fell below six clean coupons; the comparison is suspended.")
        if result["status"] != panel.PROMOTE:
            raise Problem(409, "promotion_rejected",
                          "Both mean absolute errors must strictly decrease to switch versions.")
        current = versions.promote(conn, candidate["id"])
        audit.record(conn, actor_id, "model_version.promoted", current["id"],
                     {"previous_label": incumbent["label"], "candidate_label": candidate_label,
                      "incumbent": result["incumbent"], "candidate": result["candidate"]})
    return {"current": current, "comparison": result}


def claim_order(data, actor_id):
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (GOVERNANCE_LOCK,))
        existing = orders.by_shift(conn, data.shift_key)
        if existing is not None:
            # A shift that already claimed keeps its original order and version.
            return {"created": False, "order": existing, "replayed": True,
                    "note": "Shift already claimed; original order and scores remain readable."}

        current = versions.current(conn)
        if current is None:
            raise Problem(409, "no_current_version", "No approved model version is serving production.")

        # A claim never switches versions. It does re-check, under the latest
        # merge lineage, whether the current version's own hold-out panel is
        # still clean; a merge committed before this claim is reflected here.
        recheck = panel.evaluate_panel(current, current, _lineage(conn))
        panel_status = recheck["status"]

        run = runs.retrieve(conn, current["run_id"])
        snapshot = {
            "version_label": current["label"],
            "run_id": str(current["run_id"]),
            "metrics": run["report"]["metrics"],
            "handoff": run["report"]["handoff"],
            "panel": {
                "status": panel_status,
                "eligible_coupon_count": recheck["eligible_coupon_count"],
                "withdrawn_coupon_ids": recheck["withdrawn_coupon_ids"],
                "reason": recheck["reason"],
            },
        }
        order, created = orders.place(
            conn, data.shift_key, current["id"], current["run_id"], data.capacity,
            panel_status, snapshot, actor_id,
        )
        audit.record(conn, actor_id, "production_order.claimed", order["id"],
                     {"shift_key": data.shift_key, "version_label": current["label"],
                      "panel_status": panel_status})
    return {"created": created, "order": order, "replayed": False, "panel_status": panel_status}


def get_order(shift_key):
    with pool.connection() as conn:
        order = orders.by_shift(conn, shift_key)
    if order is None:
        raise Problem(404, "order_missing", "No production order exists for this shift.")
    return order


def list_orders(limit, offset):
    with pool.connection() as conn:
        return orders.list_orders(conn, limit, offset)
