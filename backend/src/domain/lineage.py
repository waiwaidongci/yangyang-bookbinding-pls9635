"""Board-lot 拼批 lineage as a transitive equivalence relation.

A 拼批 (lot-merge) record states that two board lots come from the same
source batch. Merge records can chain — A~B and B~C imply A~C — so
hold-out eligibility must be decided on the transitive closure. The
closure is maintained here with a union-find (disjoint-set) structure.
"""


class LotLineage:
    """Union-find over board-lot identifiers built from merge pairs."""

    def __init__(self, pairs=()):
        self._parent = {}
        for left, right in pairs:
            self.union(left, right)

    def _node(self, lot):
        if lot not in self._parent:
            self._parent[lot] = lot
        return lot

    def find(self, lot):
        self._node(lot)
        root = lot
        while self._parent[root] != root:
            root = self._parent[root]
        # Path compression keeps repeated closure lookups near constant time.
        while self._parent[lot] != root:
            self._parent[lot], lot = root, self._parent[lot]
        return root

    def union(self, left, right):
        """Merge two lots. Return False when they already shared a source."""
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root == right_root:
            return False
        self._parent[right_root] = left_root
        return True

    def connected(self, left, right):
        if left not in self._parent or right not in self._parent:
            return False
        return self.find(left) == self.find(right)

    def component(self, lot):
        """All lots sharing a source with ``lot``; an unknown lot stands alone."""
        if lot not in self._parent:
            return {lot}
        root = self.find(lot)
        return {node for node in self._parent if self.find(node) == root}

    def components(self):
        groups = {}
        for node in list(self._parent):
            groups.setdefault(self.find(node), set()).add(node)
        return list(groups.values())


def lineage_components(pairs):
    """Convenience helper: the partition induced by a flat list of merge pairs."""
    return LotLineage(pairs).components()
