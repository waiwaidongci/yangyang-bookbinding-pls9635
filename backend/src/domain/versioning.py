"""Build governance inputs (fitting lots and hold-out table) from an approved run."""
from src.domain.algorithm import RESPONSES


def _actual_by_id(rows):
    return {row["id"]: row for row in rows}


def build_version_payload(run, dataset_rows):
    """Extract the data a model version needs for later panel re-evaluation.

    Fitting lots are every lot that is not marked as a whole-lot hold-out.
    Each hold-out coupon stores both versions' prediction inputs and the
    measured binding responses, so two versions can later be scored on the
    exact same panel without re-running either fit.
    """
    records = run["report"]["artifact"]["records"]
    actual = _actual_by_id(dataset_rows)
    holdout_records = [row for row in records if row["validation_lot"]]
    holdout_table = []
    for row in holdout_records:
        coupon_id = row["id"]
        if coupon_id not in actual:
            raise ValueError("Hold-out coupon is missing its measured observations.")
        measured = actual[coupon_id]
        holdout_table.append({
            "id": coupon_id,
            "lot": row["lot"],
            "pred_gap": row["predicted_gap_mm"],
            "pred_rebound": row["predicted_rebound_deg"],
            "actual_gap": measured[RESPONSES[0]],
            "actual_rebound": measured[RESPONSES[1]],
        })
    holdout_lots = {row["lot"] for row in holdout_records}
    fit_lots = sorted({row["lot"] for row in records if not row["validation_lot"]})
    if len(holdout_table) < 6:
        raise ValueError("An approved version must retain at least six hold-out coupons.")
    if not fit_lots:
        raise ValueError("An approved version must have fitting lots.")
    return {"fit_lots": fit_lots, "holdout_table": holdout_table,
            "holdout_lots": sorted(holdout_lots)}
