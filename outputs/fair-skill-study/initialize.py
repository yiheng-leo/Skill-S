"""Evaluate the three shared starter documents once per training seed."""
from concurrent.futures import ThreadPoolExecutor
from fair_shared import STARTERS, evaluate


def starter(job):
    seed, slot = job
    result = evaluate(f"fair-common/{seed}/initial/{slot}", STARTERS[slot])
    print(f"Shared starter ready: seed {seed}, slot {slot + 1}", flush=True)
    return result["tag"]


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as workers:
        list(workers.map(starter, [(s, i) for s in (101, 102, 103) for i in range(3)]))
