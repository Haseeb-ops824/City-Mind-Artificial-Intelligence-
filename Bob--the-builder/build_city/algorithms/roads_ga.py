"""roads_ga.py - Road network solver with MST + constraint healing."""

import random
from collections import deque

from ..core.city_grid import CityGrid
from ..core.constants import HOSPITAL, INDUSTRIAL, POWER_PLANT, RESIDENTIAL


class DSU:
    def __init__(self, node_count):
        self.parent_by_node = list(range(node_count))

    def find(self, node_index):
        if self.parent_by_node[node_index] == node_index:
            return node_index
        self.parent_by_node[node_index] = self.find(self.parent_by_node[node_index])
        return self.parent_by_node[node_index]

    def union(self, node_a, node_b):
        root_a = self.find(node_a)
        root_b = self.find(node_b)
        if root_a != root_b:
            self.parent_by_node[root_a] = root_b
            return True
        return False


def _get_hop_counts(adjacency, source_index, node_count):
    hop_counts = [-1] * node_count
    hop_counts[source_index] = 0
    queue = deque([source_index])
    while queue:
        current_index = queue.popleft()
        for neighbor_index in adjacency[current_index]:
            if hop_counts[neighbor_index] == -1:
                hop_counts[neighbor_index] = hop_counts[current_index] + 1
                queue.append(neighbor_index)
    return hop_counts


def _collect_candidate_edges(grid):
    candidate_edges = []
    seen_edges = set()
    for node_index in range(grid.node_count):
        for edge in grid.adj[node_index]:
            edge_a, edge_b = edge.node_a, edge.node_b
            edge_key = tuple(sorted((edge_a, edge_b)))
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                candidate_edges.append((edge_a, edge_b, edge.cost))
    return candidate_edges


def _build_mst(grid, candidate_edges):
    sorted_edges = sorted(
        candidate_edges,
        key=lambda edge_info: edge_info[2] + random.uniform(0, 0.01),
    )
    disjoint_set = DSU(grid.node_count)
    mst_edges = set()
    for edge_a, edge_b, _ in sorted_edges:
        if disjoint_set.union(edge_a, edge_b):
            mst_edges.add(tuple(sorted((edge_a, edge_b))))
    return mst_edges


def _build_mst_adjacency(grid, mst_edges):
    adjacency = [[] for _ in range(grid.node_count)]
    for node_a, node_b in mst_edges:
        adjacency[node_a].append(node_b)
        adjacency[node_b].append(node_a)
    return adjacency


def _heal_residential_hospital_rule(grid, mst_edges):
    hospitals = grid.nodes_of_type(HOSPITAL)
    if not hospitals:
        return

    for residential_node in grid.nodes_of_type(RESIDENTIAL):
        while True:
            adjacency = _build_mst_adjacency(grid, mst_edges)
            best_distances = [999] * grid.node_count
            for hospital_node in hospitals:
                hop_counts = _get_hop_counts(adjacency, hospital_node, grid.node_count)
                for node_index in range(grid.node_count):
                    if hop_counts[node_index] != -1:
                        best_distances[node_index] = min(
                            best_distances[node_index],
                            hop_counts[node_index],
                        )
            if best_distances[residential_node] <= 3:
                break

            path_edges = _shortest_path_on_grid(grid, residential_node, HOSPITAL)
            if not path_edges:
                break
            for edge_a, edge_b in path_edges[:3]:
                mst_edges.add(tuple(sorted((edge_a, edge_b))))


def _heal_power_industrial_rule(grid, mst_edges):
    industrial_nodes = grid.nodes_of_type(INDUSTRIAL)
    if not industrial_nodes:
        return

    for plant_node in grid.nodes_of_type(POWER_PLANT):
        while True:
            adjacency = _build_mst_adjacency(grid, mst_edges)
            best_distances = [999] * grid.node_count
            for industrial_node in industrial_nodes:
                hop_counts = _get_hop_counts(adjacency, industrial_node, grid.node_count)
                for node_index in range(grid.node_count):
                    if hop_counts[node_index] != -1:
                        best_distances[node_index] = min(
                            best_distances[node_index],
                            hop_counts[node_index],
                        )
            if best_distances[plant_node] <= 2:
                break

            path_edges = _shortest_path_on_grid(grid, plant_node, INDUSTRIAL)
            if not path_edges:
                break
            for edge_a, edge_b in path_edges[:2]:
                mst_edges.add(tuple(sorted((edge_a, edge_b))))


def _shortest_path_on_grid(grid, start_node, target_type):
    queue = deque([(start_node, [])])
    visited = {start_node}
    while queue:
        current_node, path_edges = queue.popleft()
        if grid.node_type[current_node] == target_type:
            return path_edges
        for edge in grid.adj[current_node]:
            neighbor_index = edge.node_b if edge.node_a == current_node else edge.node_a
            if neighbor_index not in visited:
                visited.add(neighbor_index)
                queue.append((neighbor_index, path_edges + [(current_node, neighbor_index)]))
    return []


def _build_chromosome(candidate_edges, mst_edges):
    chromosome_bits = []
    total_cost = 0.0
    for node_a, node_b, edge_cost in candidate_edges:
        if tuple(sorted((node_a, node_b))) in mst_edges:
            chromosome_bits.append(1)
            total_cost += edge_cost
        else:
            chromosome_bits.append(0)
    return chromosome_bits, total_cost


def run_ga(grid, pop_size=30, generations=60, callback=None):
    candidate_edges = _collect_candidate_edges(grid)
    mst_edges = _build_mst(grid, candidate_edges)

    _heal_residential_hospital_rule(grid, mst_edges)
    _heal_power_industrial_rule(grid, mst_edges)

    chromosome_bits, total_cost = _build_chromosome(candidate_edges, mst_edges)

    if callback:
        callback(generations, generations, total_cost)

    return chromosome_bits, total_cost, candidate_edges
