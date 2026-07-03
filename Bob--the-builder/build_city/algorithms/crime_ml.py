"""crime_ml.py - Crime risk prediction using K-Means clustering + KNN classifier.

Pipeline:
  Step 1 - K-Means clustering (manual) to enrich node features with cluster membership.
  Step 2 - K-Nearest Neighbours classification (manual) to predict crime risk level.

No external libraries (no sklearn, no numpy).
"""

import math
import random
from collections import Counter

from ..core.city_grid import CityGrid
from ..core.constants import HOSPITAL, INDUSTRIAL, RESIDENTIAL, SCHOOL

# Risk constants 
RISK_LOW    = 0
RISK_MEDIUM = 1
RISK_HIGH   = 2
RISK_LABELS = ["Low", "Medium", "High"]
RISK_COLORS = [(80, 200, 80), (240, 200, 40), (220, 60, 60)]

INF = float("inf")



# FEATURE EXTRACTION


def extract_features(grid):
    """Return (node_index, population_density, industrial_proximity) for every node."""
    feature_rows = []
    industries = grid.nodes_of_type(INDUSTRIAL)

    for node_index in range(grid.node_count):
        node_type = grid.node_type[node_index]
        if node_type == RESIDENTIAL:
            population_density = 1.0
        elif node_type in (HOSPITAL, SCHOOL):
            population_density = 0.5
        else:
            population_density = 0.1

        if industries:
            min_hops = min(
                (
                    grid.bfs_hops(ind)[node_index]
                    for ind in industries
                    if grid.bfs_hops(ind)[node_index] >= 0
                ),
                default=999,
            )
            industrial_proximity = 1.0 / (1.0 + min_hops) if min_hops < 999 else 0.0
        else:
            industrial_proximity = 0.0

        feature_rows.append((node_index, population_density, industrial_proximity))
    return feature_rows



# STEP 1 – K-MEANS CLUSTERING


def _euclidean(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def kmeans(feature_vectors, k, max_iter=100):
    """
    Standard Lloyd's K-Means.
    Returns (labels, centroids).
    """
    if len(feature_vectors) < k:
        # Edge-case: fewer points than clusters
        labels = list(range(len(feature_vectors))) + [0] * (k - len(feature_vectors))
        centroids = list(feature_vectors) + [feature_vectors[0]] * (k - len(feature_vectors))
        return labels[:len(feature_vectors)], centroids

    centroids = random.sample(feature_vectors, k)
    labels = [0] * len(feature_vectors)

    for _ in range(max_iter):
        new_labels = [
            min(range(k), key=lambda ci, fv=fv: _euclidean(fv, centroids[ci]))
            for fv in feature_vectors
        ]
        if new_labels == labels:
            break
        labels = new_labels
        for ci in range(k):
            cluster_pts = [feature_vectors[i] for i, lbl in enumerate(labels) if lbl == ci]
            if cluster_pts:
                dim = len(feature_vectors[0])
                centroids[ci] = tuple(
                    sum(pt[d] for pt in cluster_pts) / len(cluster_pts)
                    for d in range(dim)
                )
    return labels, centroids



# SYNTHETIC LABELLED DATA


def generate_crime_data(grid, feature_rows, cluster_labels):
    """Generate synthetic (feature_vector, risk_label) training pairs."""
    training_rows = []
    for (node_index, pop, ind_prox), cluster_lbl in zip(feature_rows, cluster_labels):
        score = ind_prox * 2.0 + (1.0 - pop) * 1.0 + random.gauss(0, 0.2)
        if score > 1.5:
            risk_label = RISK_HIGH
        elif score > 0.8:
            risk_label = RISK_MEDIUM
        else:
            risk_label = RISK_LOW
        training_rows.append(([pop, ind_prox, float(cluster_lbl)], risk_label))
    return training_rows



# STEP 2 – K-NEAREST NEIGHBOURS CLASSIFIER


class KNNClassifier:
    """
    K-Nearest Neighbours classifier implemented from scratch.

    Distance metric : Euclidean distance on the feature vector.
    Tie-breaking    : Lowest risk label wins (conservative prediction).
    """

    def __init__(self, k=5):
        if k < 1:
            raise ValueError("k must be >= 1")
        self.k = k
        self._training_features = []
        self._training_labels = []

    def fit(self, training_rows):
        """Store the training set (lazy learning – no actual computation here)."""
        self._training_features = [row[0] for row in training_rows]
        self._training_labels   = [row[1] for row in training_rows]

    def predict(self, query_row):
        """
        Return the predicted risk label for a single query point.

        query_row : (feature_vector, label_or_None)
        """
        query_features = query_row[0]

        if not self._training_features:
            return RISK_LOW

        distances = []
        for train_features, train_label in zip(
            self._training_features, self._training_labels
        ):
            dist = _euclidean(query_features, train_features)
            distances.append((dist, train_label))

        distances.sort(key=lambda item: item[0])
        k_nearest = distances[: self.k]

        label_counts = Counter(label for _, label in k_nearest)
        max_count = max(label_counts.values())
        # In case of a tie, pick the lower risk label (conservative prediction)
        candidates = sorted(
            [lbl for lbl, cnt in label_counts.items() if cnt == max_count]
        )
        return candidates[0]

    def __repr__(self):
        return (
            f"KNNClassifier(k={self.k}, "
            f"training_size={len(self._training_features)})"
        )



# MAIN PIPELINE


def run_pipeline(grid, k_clusters=3, k_neighbours=5):
    """
    Full crime-risk pipeline.

    Step 1 : K-Means clustering to assign each node a cluster id (used as an
             extra feature so the KNN can distinguish spatial groupings).
    Step 2 : Generate synthetic labelled data from the feature + cluster info.
    Step 3 : Train a KNN classifier on that data.
    Step 4 : Predict the risk level for every node and update the grid's edge
             weights accordingly.

    Returns a dict mapping node_index -> risk_label (0/1/2).
    """
    feature_rows = extract_features(grid)
    feature_vectors = [(row[1], row[2]) for row in feature_rows]

    cluster_labels, centroids = kmeans(feature_vectors, k=k_clusters)

    crime_rows = generate_crime_data(grid, feature_rows, cluster_labels)

    knn = KNNClassifier(k=k_neighbours)
    knn.fit(crime_rows)

    risk_map = {}
    high_risk_coords = []
    high_risk_nodes = []

    for (node_index, pop, ind_prox), cluster_lbl in zip(feature_rows, cluster_labels):
        query = ([pop, ind_prox, float(cluster_lbl)], None)
        risk_label = knn.predict(query)
        risk_map[node_index] = risk_label

        if risk_label >= RISK_MEDIUM:
            r, c = grid.pos(node_index)
            high_risk_coords.append((float(r), float(c)))
            high_risk_nodes.append(node_index)

        # Edge-weight multiplier: Low → 1.0, Medium → 1.5, High → 2.0
        multiplier = 1.0 + risk_label * 0.5
        grid.set_risk(node_index, multiplier)

    # Cluster threat areas to place police stations near the 3 highest-density zones
    police_nodes = []
    if len(high_risk_coords) >= 3:
        _, threat_centroids = kmeans(high_risk_coords, k=3)
        for cr, cc in threat_centroids:
            best_node = 0
            best_dist = INF
            for i in range(grid.node_count):
                ir, ic = grid.pos(i)
                dist = (ir - cr)**2 + (ic - cc)**2
                if dist < best_dist:
                    best_dist = dist
                    best_node = i
            police_nodes.append(best_node)
    else:
        police_nodes = random.sample(range(grid.node_count), 3)

    return risk_map, police_nodes
