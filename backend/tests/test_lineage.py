from src.domain.lineage import LotLineage, lineage_components


def test_unknown_lot_is_its_own_component():
    lineage = LotLineage()
    assert lineage.find("L9") == "L9"
    assert lineage.component("L9") == {"L9"}
    assert lineage.connected("L9", "L1") is False


def test_union_and_connected():
    lineage = LotLineage()
    assert lineage.union("A", "B") is True
    assert lineage.connected("A", "B") is True
    # Merging an already-connected pair is idempotent and reports no change.
    assert lineage.union("B", "A") is False


def test_merges_chain_transitively():
    # A~B and B~C must imply A~C even though A and C never share a record.
    lineage = LotLineage([("A", "B"), ("B", "C")])
    assert lineage.connected("A", "C") is True
    assert lineage.component("A") == {"A", "B", "C"}
    assert lineage.connected("A", "Z") is False


def test_separate_sources_stay_apart():
    lineage = LotLineage([("A", "B"), ("C", "D")])
    groups = sorted(sorted(group) for group in lineage.components())
    assert groups == [["A", "B"], ["C", "D"]]
    assert lineage.connected("B", "C") is False


def test_lineage_components_partition():
    groups = lineage_components([("A", "B"), ("B", "C"), ("D", "E")])
    normalized = sorted(sorted(group) for group in groups)
    assert normalized == [["A", "B", "C"], ["D", "E"]]


def test_component_reflects_late_merge():
    lineage = LotLineage([("A", "B")])
    assert lineage.component("C") == {"C"}
    lineage.union("C", "A")
    # A late merge pulls the previously independent lot into the same source group.
    assert lineage.component("C") == {"A", "B", "C"}
