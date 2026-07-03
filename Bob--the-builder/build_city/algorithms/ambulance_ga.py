"""ambulance_ga.py - Ambulance placement with a minimax genetic search."""

import random

from ..core.city_grid import CityGrid
from ..core.constants import INF, ILLEGAL_AMBULANCE, RESIDENTIAL


def _legal_nodes(grid):
    return [
        node_index
        for node_index in range(grid.node_count)
        if grid.node_type[node_index] not in ILLEGAL_AMBULANCE
    ]


def _precompute_distances(grid, legal_nodes):
    distance_cache = {}
    for source_index in legal_nodes:
        distances, _ = grid.dijkstra(source_index)
        distance_cache[source_index] = distances
    return distance_cache


def minimax_fitness_fast(placement_nodes, grid, citizen_nodes, distance_cache):
    if not citizen_nodes:
        return 0.0
    worst_distance = 0.0
    for citizen_index in citizen_nodes:
        best_distance = min(
            (
                distance_cache[ambulance_index][citizen_index]
                for ambulance_index in placement_nodes
                if ambulance_index in distance_cache
            ),
            default=INF,
        )
        if best_distance == INF:
            return INF
        worst_distance = max(worst_distance, best_distance)
    return worst_distance


def _random_chromosome(legal_nodes, target_count):
    return random.sample(legal_nodes, min(target_count, len(legal_nodes)))


def _tournament(population, scores, k=3):
    candidates = random.sample(range(len(population)), k)
    return min(candidates, key=lambda index: scores[index])


def _crossover(parent_a, parent_b, legal_nodes):
    combined = list(set(parent_a + parent_b))
    random.shuffle(combined)
    target_count = len(parent_a)
    child = combined[:target_count]
    while len(child) < target_count:
        candidate = random.choice(legal_nodes)
        if candidate not in child:
            child.append(candidate)
    return child


def _mutate(chromosome, legal_nodes, rate=0.15):
    mutated = list(chromosome)
    for index in range(len(mutated)):
        if random.random() < rate:
            candidate = random.choice(legal_nodes)
            if candidate not in mutated:
                mutated[index] = candidate
    return mutated


def run_ga(grid, k=3, pop_size=40, generations=80, callback=None):
    legal_nodes = _legal_nodes(grid)
    citizen_nodes = grid.nodes_of_type(RESIDENTIAL)
    if not citizen_nodes:
        citizen_nodes = list(range(grid.node_count))
    if len(legal_nodes) < k:
        k = max(1, len(legal_nodes))

    distance_cache = _precompute_distances(grid, legal_nodes)

    population = [_random_chromosome(legal_nodes, k) for _ in range(pop_size)]
    best_chromosome = population[0]
    best_score = INF

    for generation_index in range(generations):
        scores = [
            minimax_fitness_fast(chrom, grid, citizen_nodes, distance_cache)
            for chrom in population
        ]
        best_index = min(range(len(population)), key=lambda index: scores[index])
        if scores[best_index] < best_score:
            best_score = scores[best_index]
            best_chromosome = list(population[best_index])

        if callback:
            callback(generation_index, generations, best_score)

        new_population = [list(best_chromosome)]
        while len(new_population) < pop_size:
            parent_a_index = _tournament(population, scores)
            parent_b_index = _tournament(population, scores)
            child = _crossover(
                population[parent_a_index],
                population[parent_b_index],
                legal_nodes,
            )
            child = _mutate(child, legal_nodes)
            new_population.append(child)
        population = new_population

    return best_chromosome, best_score
