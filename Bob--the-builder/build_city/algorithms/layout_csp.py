"""layout_csp.py - City layout planning with CSP + min-conflicts."""

import random
import time
from collections import deque

from ..core.city_grid import CityGrid
from ..core.constants import (
    AMBULANCE_DEPOT,
    EMPTY,
    HOSPITAL,
    INDUSTRIAL,
    POWER_PLANT,
    RESIDENTIAL,
    SCHOOL,
)

ALL_TYPES = [RESIDENTIAL, HOSPITAL, SCHOOL, INDUSTRIAL, POWER_PLANT, AMBULANCE_DEPOT]

TYPE_RATIOS = {
    RESIDENTIAL: 0.51,
    SCHOOL: 0.10,
    HOSPITAL: 0.01,
    INDUSTRIAL: 0.15,
    POWER_PLANT: 0.03,
    AMBULANCE_DEPOT: 0.05,
    EMPTY: 0.15,
}


def _check_industrial_adjacency(grid, assignment_by_node):
    violation_messages = []
    for node_index, node_type in assignment_by_node.items():
        if node_type != INDUSTRIAL:
            continue
        for neighbor_index in grid.neighbours(node_index):
            neighbor_type = assignment_by_node.get(neighbor_index)
            if neighbor_type in (SCHOOL, HOSPITAL):
                neighbor_name = "School" if neighbor_type == SCHOOL else "Hospital"
                violation_messages.append(
                    f"Industrial@{grid.pos(node_index)} adjacent to "
                    f"{neighbor_name}@{grid.pos(neighbor_index)}"
                )
    return violation_messages


def _check_residential_hospital_distance(grid, assignment_by_node, max_hops=3):
    hospital_nodes = [
        node_index
        for node_index, node_type in assignment_by_node.items()
        if node_type == HOSPITAL
    ]
    residential_nodes = [
        node_index
        for node_index, node_type in assignment_by_node.items()
        if node_type == RESIDENTIAL
    ]
    if not residential_nodes or not hospital_nodes:
        return []
    reachable_residentials = set()
    for hospital_index in hospital_nodes:
        hop_counts = grid.bfs_hops(hospital_index)
        for residential_index in residential_nodes:
            if 0 <= hop_counts[residential_index] <= max_hops:
                reachable_residentials.add(residential_index)
    return [
        f"Residential@{grid.pos(residential_index)} >3 hops from hospital"
        for residential_index in residential_nodes
        if residential_index not in reachable_residentials
    ]


def _check_power_industrial_distance(grid, assignment_by_node, max_hops=2):
    power_plants = [
        node_index
        for node_index, node_type in assignment_by_node.items()
        if node_type == POWER_PLANT
    ]
    violation_messages = []
    for plant_index in power_plants:
        hop_counts = grid.bfs_hops(plant_index)
        industrial_nodes = [
            node_index
            for node_index, node_type in assignment_by_node.items()
            if node_type == INDUSTRIAL
        ]
        if not any(
            0 <= hop_counts[industrial_index] <= max_hops
            for industrial_index in industrial_nodes
        ):
            violation_messages.append(
                f"PowerPlant@{grid.pos(plant_index)} not within 2 hops of Industrial"
            )
    return violation_messages


def all_violations(grid, assignment_by_node):
    violations = []
    violations.extend(_check_industrial_adjacency(grid, assignment_by_node))
    violations.extend(_check_residential_hospital_distance(grid, assignment_by_node))
    violations.extend(_check_power_industrial_distance(grid, assignment_by_node))
    return violations


def _node_violation_count(grid, assignment_by_node, node_index):
    violation_count = 0
    node_type = assignment_by_node.get(node_index, EMPTY)
    if node_type == INDUSTRIAL:
        for neighbor_index in grid.neighbours(node_index):
            if assignment_by_node.get(neighbor_index) in (SCHOOL, HOSPITAL):
                violation_count += 1
    elif node_type in (SCHOOL, HOSPITAL):
        for neighbor_index in grid.neighbours(node_index):
            if assignment_by_node.get(neighbor_index) == INDUSTRIAL:
                violation_count += 1
    return violation_count


def _arc_is_consistent(candidate_type, neighbor_type, node_index, neighbor_index, grid):
    if neighbor_type is None:
        return True
    if neighbor_index in grid.neighbours(node_index):
        if candidate_type == INDUSTRIAL and neighbor_type in (SCHOOL, HOSPITAL):
            return False
        if neighbor_type == INDUSTRIAL and candidate_type in (SCHOOL, HOSPITAL):
            return False
    return True


class CSPSolver:
    def __init__(self, grid, fixed_nodes=None, time_limit=4.0):
        self.grid = grid
        self.fixed = fixed_nodes or {}
        self.node_count = grid.node_count
        self.time_limit_seconds = time_limit

        self.domains = {}
        for node_index in range(self.node_count):
            if node_index in self.fixed:
                self.domains[node_index] = {self.fixed[node_index]}
            else:
                self.domains[node_index] = set(ALL_TYPES)

    def solve(self):
        self.ac3()
        assignment_by_node = self._greedy_assign()
        assignment_by_node, violations = self._min_conflicts(assignment_by_node)
        return assignment_by_node, violations

    def ac3(self):
        queue = deque()
        for node_index in range(self.node_count):
            for neighbor_index in self.grid.neighbours(node_index):
                queue.append((node_index, neighbor_index))
        while queue:
            node_index, neighbor_index = queue.popleft()
            removed_types = set()
            for candidate_type in list(self.domains[node_index]):
                if not any(
                    _arc_is_consistent(
                        candidate_type,
                        neighbor_type,
                        node_index,
                        neighbor_index,
                        self.grid,
                    )
                    for neighbor_type in self.domains[neighbor_index]
                ):
                    removed_types.add(candidate_type)
            if removed_types:
                self.domains[node_index] -= removed_types
                if not self.domains[node_index]:
                    return False
                for other_neighbor in self.grid.neighbours(node_index):
                    if other_neighbor != neighbor_index:
                        queue.append((other_neighbor, node_index))
        return True

    def _greedy_assign(self):
        assignment_by_node = dict(self.fixed)
        candidate_nodes = [
            node_index
            for node_index in range(self.node_count)
            if node_index not in self.fixed
        ]
        random.shuffle(candidate_nodes)

        quota_by_type = self._build_quota()
        for node_index in candidate_nodes:
            assignment_by_node[node_index] = self._select_value_for_node(
                assignment_by_node,
                node_index,
                quota_by_type,
            )
        return assignment_by_node

    def _min_conflicts(self, assignment_by_node, max_steps=800):
        deadline = time.time() + self.time_limit_seconds
        for _ in range(max_steps):
            if time.time() > deadline:
                break
            violations = all_violations(self.grid, assignment_by_node)
            if not violations:
                return assignment_by_node, []
            conflicted_nodes = self._collect_conflicted_nodes(violations)
            conflicted_nodes -= set(self.fixed.keys())
            if not conflicted_nodes:
                break
            selected_node = random.choice(list(conflicted_nodes))
            assignment_by_node[selected_node] = self._best_value_for_node(
                assignment_by_node,
                selected_node,
            )
        return assignment_by_node, all_violations(self.grid, assignment_by_node)

    def _build_quota(self):
        remaining = self.node_count - len(self.fixed)
        quota_by_type = {}
        for node_type, ratio in TYPE_RATIOS.items():
            quota_by_type[node_type] = max(1, int(ratio * remaining))
        total_quota = sum(quota_by_type.values())
        for node_type in quota_by_type:
            quota_by_type[node_type] = max(
                1,
                round(quota_by_type[node_type] * remaining / total_quota),
            )
        return quota_by_type

    def _select_value_for_node(self, assignment_by_node, node_index, quota_by_type):
        domain_values = list(self.domains[node_index])
        random.shuffle(domain_values)

        def sort_key(candidate_type):
            is_arc_clean = all(
                _arc_is_consistent(
                    candidate_type,
                    assignment_by_node.get(neighbor_index),
                    node_index,
                    neighbor_index,
                    self.grid,
                )
                for neighbor_index in self.grid.neighbours(node_index)
                if neighbor_index in assignment_by_node
            )
            has_quota = quota_by_type.get(candidate_type, 0) > 0
            return (not is_arc_clean, not has_quota)

        domain_values.sort(key=sort_key)
        chosen_type = domain_values[0] if domain_values else RESIDENTIAL
        if chosen_type in quota_by_type and quota_by_type[chosen_type] > 0:
            quota_by_type[chosen_type] -= 1
        return chosen_type

    def _collect_conflicted_nodes(self, violations):
        import re

        conflicted_nodes = set()
        for violation_message in violations:
            for match in re.finditer(r"\((\d+),\s*(\d+)\)", violation_message):
                row_index, col_index = int(match.group(1)), int(match.group(2))
                conflicted_nodes.add(self.grid.idx(row_index, col_index))
        return conflicted_nodes

    def _best_value_for_node(self, assignment_by_node, node_index):
        best_type = assignment_by_node[node_index]
        best_score = len(
            all_violations(self.grid, {**assignment_by_node, node_index: best_type})
        )
        domain_values = list(self.domains[node_index])
        for candidate_type in random.sample(domain_values, min(len(domain_values), 6)):
            score = len(
                all_violations(
                    self.grid,
                    {**assignment_by_node, node_index: candidate_type},
                )
            )
            if score < best_score:
                best_score = score
                best_type = candidate_type
        return best_type
