import pytest

from src.domain import versioning


HOLDOUT_IDS = ["c1", "c2", "c3", "c4", "c5", "c6"]
HOLDOUT_LOTS = ["hA", "hA", "hB", "hB", "hC", "hC"]


def _records(holdout_ids=None):
    holdout_ids = HOLDOUT_IDS if holdout_ids is None else holdout_ids
    records = []
    for index, coupon_id in enumerate(HOLDOUT_IDS):
        records.append({
            "id": coupon_id, "lot": HOLDOUT_LOTS[index],
            "validation_lot": coupon_id in holdout_ids,
            "predicted_gap_mm": 2.1, "predicted_rebound_deg": 16.0,
        })
    records.append({"id": "c7", "lot": "f1", "validation_lot": False,
                    "predicted_gap_mm": 2.0, "predicted_rebound_deg": 15.0})
    return records


def _run(records):
    return {"report": {"artifact": {"records": records}}}


def _rows():
    rows = [
        {"id": coupon_id, "prototype_gap_mm": 2.0, "hinge_rebound_deg": 15.0}
        for coupon_id in HOLDOUT_IDS
    ]
    rows.append({"id": "c7", "prototype_gap_mm": 2.0, "hinge_rebound_deg": 15.0})
    return rows


def test_build_payload_separates_fit_and_holdout():
    payload = versioning.build_version_payload(_run(_records()), _rows())
    assert payload["fit_lots"] == ["f1"]
    assert payload["holdout_lots"] == ["hA", "hB", "hC"]
    table = {row["id"]: row for row in payload["holdout_table"]}
    assert set(table) == set(HOLDOUT_IDS)
    first = table["c1"]
    assert first["lot"] == "hA"
    assert first["pred_gap"] == 2.1 and first["pred_rebound"] == 16.0
    assert first["actual_gap"] == 2.0 and first["actual_rebound"] == 15.0


def test_build_payload_rejects_too_few_holdouts():
    # Only four hold-out coupons remain (below the six-coupon minimum).
    records = _records(holdout_ids=["c1", "c2", "c3", "c4"])
    with pytest.raises(ValueError):
        versioning.build_version_payload(_run(records), _rows())


def test_build_payload_rejects_missing_measurements():
    rows = [row for row in _rows() if row["id"] != "c1"]
    with pytest.raises(ValueError):
        versioning.build_version_payload(_run(_records()), rows)
