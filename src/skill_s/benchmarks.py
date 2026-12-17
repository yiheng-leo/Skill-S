"""Generate reproducible, JSON-serializable constructive optimization instances."""

import argparse
import json
import math
import random


def _positive_integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _point(rng):
    return [rng.random(), rng.random()]


def tsp(n_cities, *, seed, distribution="uniform"):
    """Euclidean TSP in the unit square. Coordinates are in visit-index order."""
    _positive_integer(n_cities, "n_cities")
    if n_cities < 2:
        raise ValueError("TSP needs at least two cities")
    rng = random.Random(seed)
    if distribution == "uniform":
        coordinates = [_point(rng) for _ in range(n_cities)]
    elif distribution == "clustered":
        centers = [_point(rng) for _ in range(min(5, n_cities))]
        coordinates = []
        for _ in range(n_cities):
            center = rng.choice(centers)
            coordinates.append([min(1.0, max(0.0, rng.gauss(v, 0.06))) for v in center])
    else:
        raise ValueError("TSP distribution must be uniform or clustered")
    return {"family": "tsp", "seed": seed, "distribution": distribution,
            "coordinates": coordinates}


def cvrp(n_customers, *, seed, capacity=40):
    """Euclidean CVRP with one depot, homogeneous vehicles and integer demands."""
    _positive_integer(n_customers, "n_customers")
    _positive_integer(capacity, "capacity")
    rng = random.Random(seed)
    coordinates = [_point(rng) for _ in range(n_customers + 1)]
    demands = [0] + [rng.randint(1, min(9, capacity)) for _ in range(n_customers)]
    return {"family": "cvrp", "seed": seed, "distribution": "uniform",
            "depot": 0, "coordinates": coordinates, "demands": demands, "capacity": capacity}


def bin_packing(n_items, *, seed, capacity=100, shape=3.0, scale=40.0):
    """Online bin packing. Items are positive integers in arrival order."""
    _positive_integer(n_items, "n_items")
    _positive_integer(capacity, "capacity")
    if not all(math.isfinite(v) and v > 0 for v in (shape, scale)):
        raise ValueError("Weibull shape and scale must be finite and positive")
    rng = random.Random(seed)
    items = [round(min(capacity, max(1, rng.weibullvariate(scale, shape))))
             for _ in range(n_items)]
    return {"family": "bp", "seed": seed, "distribution": "weibull",
            "capacity": capacity, "shape": shape, "scale": scale, "items": items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="family", required=True)
    for family in ("tsp", "cvrp", "bp"):
        cmd = sub.add_parser(family)
        cmd.add_argument("--size", required=True, type=int,
                         help="Number of cities, customers (excluding depot), or items.")
        cmd.add_argument("--seed", required=True, type=int)
        if family == "tsp":
            cmd.add_argument("--distribution", choices=("uniform", "clustered"), default="uniform")
        else:
            cmd.add_argument("--capacity", type=int, default=40 if family == "cvrp" else 100)
        if family == "bp":
            cmd.add_argument("--shape", type=float, default=3.0)
            cmd.add_argument("--scale", type=float, default=40.0)
    args = vars(parser.parse_args())
    generate = {"tsp": tsp, "cvrp": cvrp, "bp": bin_packing}[args.pop("family")]
    try:
        instance = generate(args.pop("size"), **args)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(instance, allow_nan=False))


if __name__ == "__main__":
    main()
