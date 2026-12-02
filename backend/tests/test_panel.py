import pytest

from src.domain.lineage import LotLineage
from src.domain import panel


HOLDOUT_LOTS = [f"h{i}" for i in range(1, 9)]
ACTUAL_GAP, ACTUAL_REBOUND = 2.0, 15.0


def _holdout_rows(pred_gap, pred_rebound, lots=HOLDOUT_LOTS):
    return [
        {
            "id": f"c{i + 1}", "lot": lot,
            "pred_gap": pred_gap, "pred_rebound": pred_rebound,
            "actual_gap": ACTUAL_GAP, "actual_rebound": ACTUAL_REBOUND,
        }
        for i, lot in enumerate(lots)
    ]


def _version(pred_gap, pred_rebound, fit_lots, lots=HOLDOUT_LOTS):
    return {"label": "v", "fit_lots": sorted(fit_lots),
            "holdout_table": _holdout_rows(pred_gap, pred_rebound, lots)}


@pytest.fixture
def incumbent():
    # gap error 1.0, rebound error 2.0 on every coupon.
    return _version(3.0, 17.0, {"fit-old"})


def _candidate(pred_gap, pred_rebound, fit_lots=None, lots=HOLDOUT_LOTS):
    return _version(pred_gap, pred_rebound, fit_lots or {"fit-new"}, lots)


def test_shared_panel_is_the_intersection(incumbent):
    smaller = _candidate(2.5, 16.0, lots=HOLDOUT_LOTS[:7])  # omits coupon c8
    assert panel.shared_holdout(incumbent, smaller) == [f"c{i}" for i in range(1, 8)]


def test_promotes_when_both_mae_strictly_decrease(incumbent):
    candidate = _candidate(2.5, 16.0)  # gap err 0.5, rebound err 1.0
    result = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert result["status"] == panel.PROMOTE
    assert result["gap_decreased"] and result["rebound_decreased"]
    assert result["incumbent"][panel.METRIC_GAP] == 1.0
    assert result["incumbent"][panel.METRIC_REBOUND] == 2.0
    assert result["candidate"][panel.METRIC_GAP] == 0.5
    assert result["candidate"][panel.METRIC_REBOUND] == 1.0
    assert result["eligible_coupon_count"] == 8
    assert result["withdrawn_coupon_ids"] == []


def test_retains_when_only_one_metric_improves(incumbent):
    candidate = _candidate(2.5, 18.0)  # gap improves, rebound worsens
    result = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert result["status"] == panel.RETAIN
    assert result["gap_decreased"] is True
    assert result["rebound_decreased"] is False


def test_retains_on_exact_tie(incumbent):
    candidate = _candidate(3.0, 17.0)  # identical errors -> no strict decrease
    result = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert result["status"] == panel.RETAIN
    assert result["improvement"][panel.METRIC_GAP] == 0.0


def test_late_merge_withdraws_whole_source_group(incumbent):
    candidate = _candidate(2.5, 16.0)
    # h1 is linked through an intermediary to a fitting lot of the incumbent.
    lineage = LotLineage([("h1", "mid"), ("mid", "fit-old")])
    result = panel.evaluate_panel(incumbent, candidate, lineage)
    assert result["withdrawn_lots"] == ["h1"]
    assert result["withdrawn_coupon_ids"] == ["c1"]
    assert result["withdrawn_reasons"]["h1"] == "fit-old"
    assert result["eligible_coupon_count"] == 7
    # Seven clean coupons remain, so the comparison still completes.
    assert result["status"] == panel.PROMOTE


def test_merge_between_two_holdout_lots_keeps_panel_clean(incumbent):
    candidate = _candidate(2.5, 16.0)
    lineage = LotLineage([("h1", "h2")])  # both are hold-outs, neither fit
    result = panel.evaluate_panel(incumbent, candidate, lineage)
    assert result["withdrawn_lots"] == []
    assert result["eligible_coupon_count"] == 8


def test_direct_fit_lot_in_holdout_is_withdrawn(incumbent):
    # A hold-out lot that is itself a fitting lot of the candidate.
    candidate = _candidate(2.5, 16.0, fit_lots={"fit-new", "h3"})
    result = panel.evaluate_panel(incumbent, candidate, LotLineage())
    assert result["withdrawn_lots"] == ["h3"]
    assert result["withdrawn_coupon_ids"] == ["c3"]


def test_suspended_when_fewer_than_six_clean_coupons(incumbent):
    candidate = _candidate(2.5, 16.0)
    # Three hold-out groups get connected to a fitting lot -> only five remain.
    lineage = LotLineage([(lot, "fit-new") for lot in ("h1", "h2", "h3")])
    result = panel.evaluate_panel(incumbent, candidate, lineage)
    assert result["status"] == panel.SUSPENDED
    assert result["decision"] == panel.SUSPENDED
    assert result["eligible_coupon_count"] == 5
    assert result["incumbent"] is None and result["candidate"] is None


def test_metrics_recomputed_only_on_eligible_coupons(incumbent):
    # Candidate ties the incumbent on the withdrawn coupon but beats it elsewhere.
    candidate = _candidate(2.5, 16.0)
    lineage = LotLineage([("h1", "fit-old")])
    result = panel.evaluate_panel(incumbent, candidate, lineage)
    eligible = result["eligible_coupon_ids"]
    assert "c1" not in eligible and len(eligible) == 7
    # MAE is computed strictly over the seven eligible coupons.
    assert result["candidate"][panel.METRIC_GAP] == pytest.approx(0.5)
    assert result["candidate"][panel.METRIC_REBOUND] == pytest.approx(1.0)
