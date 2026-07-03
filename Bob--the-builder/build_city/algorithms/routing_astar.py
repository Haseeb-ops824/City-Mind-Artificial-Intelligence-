"""routing_astar.py - A* routing for emergency response."""

import heapq

from ..core.city_grid import CityGrid
from ..core.constants import INF


def _manhattan_distance(grid, node_a, node_b):
    row_a, col_a = grid.pos(node_a)
    row_b, col_b = grid.pos(node_b)
    return abs(row_a - row_b) + abs(col_a - col_b)


def astar(grid, start_node, goal_node):
    heuristic = lambda node_index: _manhattan_distance(grid, node_index, goal_node)
    open_set = [(heuristic(start_node), 0.0, start_node)]
    cost_so_far = {start_node: 0.0}
    came_from = {}
    closed = set()

    while open_set:
        estimated_total, path_cost, current_node = heapq.heappop(open_set)
        if current_node in closed:
            continue
        if current_node == goal_node:
            path_nodes = []
            path_cursor = current_node
            while path_cursor in came_from:
                path_nodes.append(path_cursor)
                path_cursor = came_from[path_cursor]
            path_nodes.append(start_node)
            path_nodes.reverse()
            return path_cost, path_nodes
        closed.add(current_node)
        for edge in grid.adj[current_node]:
            neighbor_index = edge.node_b if edge.node_a == current_node else edge.node_a
            edge_cost = edge.effective_cost
            if edge_cost == INF or neighbor_index in closed:
                continue
            next_cost = path_cost + edge_cost
            if next_cost < cost_so_far.get(neighbor_index, INF):
                cost_so_far[neighbor_index] = next_cost
                came_from[neighbor_index] = current_node
                heapq.heappush(
                    open_set,
                    (next_cost + heuristic(neighbor_index), next_cost, neighbor_index),
                )

    return INF, []


def plan_route(grid, start_node, targets):
    remaining_targets = list(targets)
    current_node = start_node
    full_path = [start_node]
    total_cost = 0.0

    while remaining_targets:
        best_cost = INF
        best_target = None
        best_path = []
        for target_node in remaining_targets:
            cost, path_nodes = astar(grid, current_node, target_node)
            if cost < best_cost:
                best_cost = cost
                best_target = target_node
                best_path = path_nodes
        if best_target is None:
            break
        remaining_targets.remove(best_target)
        full_path.extend(best_path[1:])
        total_cost += best_cost
        current_node = best_target

    return full_path, total_cost


def replan(grid, current_pos, remaining_targets):
    return plan_route(grid, current_pos, remaining_targets)
