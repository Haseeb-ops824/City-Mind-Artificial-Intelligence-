"""edge.py - Road edge representation."""

from .constants import INF


class Edge:
    def __init__(self, node_a, node_b, cost=1.0):
        self.node_a = node_a
        self.node_b = node_b
        self.cost = cost
        self.is_flooded = False
        self.risk_multiplier = 1.0

    @property
    def effective_cost(self):
        if self.is_flooded:
            return INF
        return self.cost * self.risk_multiplier
