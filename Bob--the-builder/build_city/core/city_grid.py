"""city_grid.py - Core data model for the city grid."""

from .constants import EMPTY, INF, RESIDENTIAL
from .edge import Edge


class CityGrid:
    def __init__(self, row_count, col_count):
        self.rows = row_count
        self.cols = col_count
        self.node_count = row_count * col_count

        self.node_type = [EMPTY] * self.node_count
        self.adj = [[] for _ in range(self.node_count)]
        self._edge_by_nodes = {}

        self._build_grid_edges()

    def idx(self, row_index, col_index):
        return row_index * self.cols + col_index

    def pos(self, node_index):
        return divmod(node_index, self.cols)

    def neighbours(self, node_index):
        row_index, col_index = self.pos(node_index)
        neighbor_indices = []
        for row_offset, col_offset in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            neighbor_row = row_index + row_offset
            neighbor_col = col_index + col_offset
            if 0 <= neighbor_row < self.rows and 0 <= neighbor_col < self.cols:
                neighbor_indices.append(self.idx(neighbor_row, neighbor_col))
        return neighbor_indices

    def get_edge(self, node_a, node_b):
        return self._edge_by_nodes.get(frozenset([node_a, node_b]))

    def set_flood(self, node_a, node_b, flooded=True):
        edge = self.get_edge(node_a, node_b)
        if edge:
            edge.is_flooded = flooded

    def set_risk(self, node_index, risk_multiplier):
        for edge in self.adj[node_index]:
            edge.risk_multiplier = max(edge.risk_multiplier, risk_multiplier)

    def recalculate_edge_costs(self):
        for node_index in range(self.node_count):
            node_type = self.node_type[node_index]
            for edge in self.adj[node_index]:
                neighbor_index = edge.node_b if edge.node_a == node_index else edge.node_a
                neighbor_type = self.node_type[neighbor_index]
                if node_type == RESIDENTIAL or neighbor_type == RESIDENTIAL:
                    edge.cost = 0.8
                else:
                    edge.cost = 1.0

    def dijkstra(self, source_index):
        import heapq

        distances = [INF] * self.node_count
        distances[source_index] = 0.0
        previous = [-1] * self.node_count
        priority_queue = [(0.0, source_index)]
        while priority_queue:
            current_cost, current_index = heapq.heappop(priority_queue)
            if current_cost > distances[current_index]:
                continue
            for edge in self.adj[current_index]:
                neighbor_index = edge.node_b if edge.node_a == current_index else edge.node_a
                edge_cost = edge.effective_cost
                if edge_cost == INF:
                    continue
                next_cost = distances[current_index] + edge_cost
                if next_cost < distances[neighbor_index]:
                    distances[neighbor_index] = next_cost
                    previous[neighbor_index] = current_index
                    heapq.heappush(priority_queue, (next_cost, neighbor_index))
        return distances, previous

    def shortest_path(self, source_index, target_index):
        distances, previous = self.dijkstra(source_index)
        if distances[target_index] == INF:
            return INF, []
        path_indices = []
        current_index = target_index
        while current_index != -1:
            path_indices.append(current_index)
            current_index = previous[current_index]
        path_indices.reverse()
        return distances[target_index], path_indices

    def bfs_hops(self, source_index):
        from collections import deque

        hop_counts = [-1] * self.node_count
        hop_counts[source_index] = 0
        queue = deque([source_index])
        while queue:
            current_index = queue.popleft()
            for edge in self.adj[current_index]:
                neighbor_index = edge.node_b if edge.node_a == current_index else edge.node_a
                if hop_counts[neighbor_index] == -1 and not edge.is_flooded:
                    hop_counts[neighbor_index] = hop_counts[current_index] + 1
                    queue.append(neighbor_index)
        return hop_counts

    def nodes_of_type(self, node_type):
        return [
            node_index
            for node_index, node_type_value in enumerate(self.node_type)
            if node_type_value == node_type
        ]

    def reset_types(self):
        self.node_type = [EMPTY] * self.node_count

    def int_idx(self, row_index, col_index):
        return row_index * (self.cols + 1) + col_index

    def int_pos(self, intersection_index):
        return divmod(intersection_index, self.cols + 1)

    def get_road_int_pair(self, node_a, node_b):
        row_a, col_a = self.pos(node_a)
        row_b, col_b = self.pos(node_b)
        if row_a == row_b:
            col_index = max(col_a, col_b)
            return self.int_idx(row_a, col_index), self.int_idx(row_a + 1, col_index)
        row_index = max(row_a, row_b)
        return self.int_idx(row_index, col_a), self.int_idx(row_index, col_a + 1)

    def _build_grid_edges(self):
        for row_index in range(self.rows):
            for col_index in range(self.cols):
                node_index = self.idx(row_index, col_index)
                for neighbor_index in self.neighbours(node_index):
                    if neighbor_index > node_index:
                        edge = Edge(node_index, neighbor_index)
                        self.adj[node_index].append(edge)
                        self.adj[neighbor_index].append(edge)
                        self._edge_by_nodes[frozenset([node_index, neighbor_index])] = edge
