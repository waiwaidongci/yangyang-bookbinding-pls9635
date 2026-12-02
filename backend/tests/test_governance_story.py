"""End-to-end domain story covering the five stated governance rules."""
from src.domain.lineage import LotLineage
from src.domain import panel, versioning


def _version(label, gap_pred, rebound_pred, fit_lots, holdout_lots, actual_gap=2.0, actual_rebound=15.0):
    table = [
        {"id": f"c{i + 1}", "lot": lot,
         "pred_gap": gap_pred, "pred_rebound": rebound_pred,
         "actual_gap": actual_gap, "actual_rebound": actual_rebound}
        for i, lot in enumerate(holdout_lots)
    ]
    return {"label": label, "fit_lots": sorted(fit_lots), "holdout_table": table}


def test_full_promotion_then_late_merge_suspension():
    holdout_lots = [f"h{i}" for i in range(1, 9)]
    incumbent = _version("v1", 3.0, 17.0, {"fit-a"}, holdout_lots)
    candidate = _version("v2", 2.5, 16.0, {"fit-b"}, holdout_lots)

    # Rule 1 + 2: clean shared panel, both MAE strictly decrease -> switch version.
    decision = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert decision["status"] == panel.PROMOTE
    assert decision["eligible_coupon_count"] == 8

    # Rule 3a: a late merge chains a hold-out lot to a fitting lot -> group exits.
    lineage = LotLineage([("h1", "x"), ("x", "fit-a")])
    decision = panel.evaluate_panel(incumbent, candidate, lineage)
    assert decision["withdrawn_lots"] == ["h1"]
    assert decision["eligible_coupon_count"] == 7
    assert decision["status"] == panel.PROMOTE  # still >= 6 clean coupons

    # Rule 3b: enough groups exit that fewer than six remain -> suspended.
    for lot in ("h2", "h3"):
        lineage.union(lot, "fit-b")
    decision = panel.evaluate_panel(incumbent, candidate, lineage)
    assert decision["status"] == panel.SUSPENDED
    assert decision["eligible_coupon_count"] == 5
    assert decision["incumbent"] is None


def test_retained_when_rebound_only_ties():
    holdout_lots = [f"h{i}" for i in range(1, 9)]
    incumbent = _version("v1", 3.0, 17.0, {"fit-a"}, holdout_lots)
    # Gap improves but rebound is identical -> no strict decrease on both.
    candidate = _version("v2", 2.5, 17.0, {"fit-b"}, holdout_lots)
    decision = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert decision["status"] == panel.RETAIN
    assert decision["gap_decreased"] is True
    assert decision["rebound_decreased"] is False


def test_self_computed_panel_matches_stored_payload_shape():
    # A payload produced from a run report must be directly usable by the panel.
    records = [
        {"id": f"c{i + 1}", "lot": lot, "validation_lot": True,
         "predicted_gap_mm": 3.0, "predicted_rebound_deg": 17.0}
        for i, lot in enumerate([f"h{i}" for i in range(1, 9)])
    ]
    records.append({"id": "c9", "lot": "f1", "validation_lot": False,
                    "predicted_gap_mm": 3.0, "predicted_rebound_deg": 17.0})
    rows = [{"id": f"c{i + 1}", "prototype_gap_mm": 2.0, "hinge_rebound_deg": 15.0}
            for i in range(9)]
    payload = versioning.build_version_payload({"report": {"artifact": {"records": records}}}, rows)
    version = {"label": "v1", **payload}
    decision = panel.evaluate_panel(version, version, LotLineage())
    # Same version vs itself: clean panel, identical errors -> retain (no decrease).
    assert decision["status"] == panel.RETAIN
    assert decision["eligible_coupon_count"] == 8
