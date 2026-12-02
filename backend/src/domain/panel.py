"""Shared hold-out panel and two-version promotion comparison.

Two approved board models are compared on *the same* hold-out coupons
(the 留出样块 group). A coupon only qualifies while none of its same-source
lots — following the transitive 拼批 closure — ever entered the fitting
lots of either version. The newer version takes over only when **both**
mean absolute errors (cover gap and hinge rebound) strictly decrease.
"""


# Minimum number of qualifying hold-out coupons required for a valid panel.
MIN_PANEL_COUPONS = 6
METRIC_GAP = "holdout_gap_mae_mm"
METRIC_REBOUND = "holdout_rebound_mae_deg"
SUSPENDED = "suspended"
PROMOTE = "promote"
RETAIN = "retain"


def _index(version):
    return {row["id"]: row for row in version["holdout_table"]}


def _mae(rows, kind):
    return round(
        sum(abs(row[f"pred_{kind}"] - row[f"actual_{kind}"]) for row in rows) / len(rows),
        6,
    )


def shared_holdout(incumbent, candidate):
    """Coupon ids that are hold-outs of both versions (the common panel)."""
    return sorted(set(_index(incumbent)) & set(_index(candidate)))


def eligible_lots_for(version, shared_lots, lineage):
    """Shared hold-out lots that stay independent of this version's fitting lots."""
    fit_lots = set(version["fit_lots"])
    return [
        lot for lot in shared_lots
        if lot not in fit_lots and not (lineage.component(lot) & fit_lots)
    ]


def evaluate_panel(incumbent, candidate, lineage):
    """Compare two approved versions on their shared, uncontaminated panel.

    A late merge that connects a panel lot to any fitting lot withdraws that
    whole source group from the comparison. When fewer than
    ``MIN_PANEL_COUPONS`` coupons remain, the comparison is ``suspended``.
    Otherwise the candidate replaces the incumbent only when both the gap and
    the rebound mean absolute error strictly decrease.
    """
    old_index, new_index = _index(incumbent), _index(candidate)
    common_ids = sorted(set(old_index) & set(new_index))
    shared_lots = sorted({old_index[cid]["lot"] for cid in common_ids})

    all_fit = set(incumbent["fit_lots"]) | set(candidate["fit_lots"])
    eligible_lots, withdrawn_lots, withdrawn_reasons = [], {}, {}
    for lot in shared_lots:
        component = lineage.component(lot)
        touched = sorted(component & all_fit)
        if lot in all_fit or touched:
            withdrawn_lots[lot] = True
            withdrawn_reasons[lot] = touched[0] if touched else "fit_lot"
        else:
            eligible_lots.append(lot)

    eligible_ids = [cid for cid in common_ids if old_index[cid]["lot"] in eligible_lots]
    withdrawn_ids = [cid for cid in common_ids if old_index[cid]["lot"] in withdrawn_lots]

    base = {
        "panel_coupon_ids": common_ids,
        "eligible_coupon_ids": eligible_ids,
        "withdrawn_coupon_ids": withdrawn_ids,
        "withdrawn_lots": sorted(withdrawn_lots),
        "withdrawn_reasons": withdrawn_reasons,
        "eligible_coupon_count": len(eligible_ids),
        "required_coupon_count": MIN_PANEL_COUPONS,
    }

    if len(eligible_ids) < MIN_PANEL_COUPONS:
        return {**base, "status": SUSPENDED, "decision": SUSPENDED,
                "reason": "fewer_than_six_clean_holdout_coupons",
                "incumbent": None, "candidate": None}

    old_rows = [old_index[cid] for cid in eligible_ids]
    new_rows = [new_index[cid] for cid in eligible_ids]
    old_gap, old_rebound = _mae(old_rows, "gap"), _mae(old_rows, "rebound")
    new_gap, new_rebound = _mae(new_rows, "gap"), _mae(new_rows, "rebound")
    gap_better, rebound_better = new_gap < old_gap, new_rebound < old_rebound
    promotes = gap_better and rebound_better

    return {
        **base,
        "status": PROMOTE if promotes else RETAIN,
        "decision": PROMOTE if promotes else RETAIN,
        "reason": "both_mae_decreased" if promotes else "not_both_mae_decreased",
        "incumbent": {METRIC_GAP: old_gap, METRIC_REBOUND: old_rebound},
        "candidate": {METRIC_GAP: new_gap, METRIC_REBOUND: new_rebound},
        "improvement": {METRIC_GAP: round(old_gap - new_gap, 6),
                        METRIC_REBOUND: round(old_rebound - new_rebound, 6)},
        "gap_decreased": gap_better,
        "rebound_decreased": rebound_better,
    }
