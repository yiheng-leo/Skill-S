"""Trusted, per-instance constructive objectives for TSP, CVRP and online packing."""

import math
from operator import index


def nearest_tsp(current, depot, unvisited, distances):
    return min(unvisited, key=lambda node: distances[current][node])


def nearest_cvrp(current, depot, unvisited, capacity_left, demands, distances):
    return min(unvisited, key=lambda node: distances[current][node])


def best_fit(item, bins):
    return [-space for space in bins]


REFERENCES = {"tsp": nearest_tsp, "cvrp": nearest_cvrp, "bp": best_fit}
ENTRY = {"tsp": "select_next_node", "cvrp": "select_next_node", "bp": "score"}
TASKS = {
    "tsp": """Write select_next_node(current, depot, unvisited, distances) -> int.
Build a closed Euclidean tour, minimizing length. Choose an ID from unvisited.
distances[i][j] is the distance between nodes. The route starts at depot=0.""",
    "cvrp": """Write select_next_node(current, depot, unvisited, capacity_left, demands, distances) -> int.
Minimize total closed route length. unvisited contains only capacity-feasible customers.
You may choose depot=0 for an early return when away from it. If no customer fits,
the evaluator returns to the depot automatically and reloads. demands[i] is demand.""",
    "bp": """Write score(item, bins) -> sequence of numeric scores, one per candidate bin.
Pack each arriving integer item irrevocably and minimize bins used. bins gives remaining
capacities of feasible open bins, followed by one fresh empty bin. Highest score wins;
ties use the first candidate. Future items are unknown.""",
}
CONTRACT = ("Use Python 3.10+ and its standard library. Inputs are Python scalars and "
            "immutable tuples; treat them as read-only. Return deterministic decisions.")


def objective(instance, heuristic, *, record=None):
    family = instance["family"]
    if family == "bp":
        free = []
        for item in instance["items"]:
            ids = [i for i, space in enumerate(free) if space >= item]
            spaces = tuple(free[i] for i in ids) + (instance["capacity"],)
            scores = tuple(float(s) for s in heuristic(item, spaces))
            if len(scores) != len(spaces) or not all(map(math.isfinite, scores)):
                raise ValueError("expected one finite score per feasible bin")
            choice = max(range(len(scores)), key=scores.__getitem__)
            if record is not None:
                record.append(choice)
            if choice == len(ids):
                free.append(instance["capacity"] - item)
            else:
                free[ids[choice]] -= item
        return len(free)

    coords = instance["coordinates"]
    distances = tuple(tuple(math.dist(a, b) for b in coords) for a in coords)
    remaining = set(range(1, len(coords)))
    demands = tuple(instance.get("demands", ()))
    capacity = instance.get("capacity", 0)
    left = capacity
    current = 0
    cost = 0.0
    while remaining:
        if family == "tsp":
            feasible = tuple(sorted(remaining, key=lambda j: (distances[current][j], j)))
            action = heuristic(current, 0, feasible, distances)
        else:
            feasible = tuple(sorted(j for j in remaining if demands[j] <= left))
            action = heuristic(current, 0, feasible, left, demands, distances) if feasible else 0
        if isinstance(action, bool):
            raise ValueError("expected an integer node ID")
        node = index(action)
        if family == "cvrp" and node == 0 and current != 0:
            left = capacity
        elif node in feasible:
            remaining.remove(node)
            if family == "cvrp":
                left -= demands[node]
        else:
            raise ValueError(f"invalid next node {node}")
        if record is not None and feasible:
            record.append(node)
        cost += distances[current][node]
        current = node
    return cost + distances[current][0]


def reference_cost(instance):
    return objective(instance, REFERENCES[instance["family"]])


def gap(cost, reference):
    if reference <= 0:
        raise ValueError("relative gap needs a positive reference")
    return 100.0 * (cost / reference - 1.0)


def replay_cost(instance, actions):
    """Recompute the true objective outside the worker from submitted decisions."""
    if not isinstance(actions, list) or any(type(a) is not int for a in actions):
        raise ValueError("expected a list of integer decisions")
    decisions = iter(actions)

    def replay(*args):
        try:
            action = next(decisions)
        except StopIteration:
            raise ValueError("incomplete decision trace") from None
        if instance["family"] == "bp":
            bins = args[1]
            if action < 0 or action >= len(bins):
                raise ValueError("invalid bin index")
            return [int(i == action) for i in range(len(bins))]
        return action

    cost = objective(instance, replay)
    if next(decisions, None) is not None:
        raise ValueError("surplus decisions")
    return cost
