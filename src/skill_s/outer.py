"""Skill-S population operators and greedy, family-balanced survivor selection."""
from dataclasses import dataclass
from itertools import combinations
from statistics import fmean


FAMILIES = ("tsp", "cvrp", "bp")
FORMAT = """Return one Markdown skill with exactly these second-level headings, in order:
## Design principle
## TSP
## CVRP
## Bin packing
## Failure modes
Describe one actionable constructive design principle and its application to each
task. Write "None identified" when no specific failure mode is known. Return the
skill itself; the inner agent will write the code."""
CS = ("These two skills guide the same design paradigm and have different performance "
      "patterns. Create one distinct skill that could cover cases the population "
      "handles poorly. You may draw on either parent's ideas.")
LS = "Please create an improved version of this skill. Preserve its main approach."
SEEDS = ("look ahead one decision", "preserve scarce capacity", "consider regret",
         "exploit local structure", "delay irreversible decisions", "balance immediate cost and slack",
         "adapt to the construction stage", "compare candidates against local alternatives",
         "avoid stranded resources", "identify opportunities for a tight fit")
HEADINGS = ("## Design principle", "## TSP", "## CVRP", "## Bin packing", "## Failure modes")


def valid_skill(text):
    lines = text.splitlines()
    headers = [i for i, line in enumerate(lines) if line.startswith("## ")]
    return (tuple(lines[i].strip() for i in headers) == HEADINGS
            and all(any(line.strip() for line in lines[i+1:j])
                    for i, j in zip(headers, headers[1:] + [len(lines)])))


@dataclass
class Member:
    id: str
    skill: str
    operator: str
    parents: list[str]
    heuristics: dict
    gaps: dict  # family -> per-instance percent gaps; None denotes an invalid solution


def quality(profile):
    """Lexicographic: minimize uncovered fraction, then equal-weight mean gap."""
    uncovered = fmean(sum(v is None for v in profile[f]) / len(profile[f]) for f in FAMILIES)
    loss = fmean(sum(v for v in profile[f] if v is not None) / len(profile[f]) for f in FAMILIES)
    return uncovered, loss


def merge(a, b):
    return {f: [min((v for v in pair if v is not None), default=None)
                for pair in zip(a[f], b[f], strict=True)] for f in FAMILIES}


def survivors(pool, n):
    if not 1 <= n <= len(pool):
        raise ValueError("population size exceeds candidate pool")
    pool = list(pool)
    first = min(pool, key=lambda m: quality(m.gaps))
    chosen = [first]
    coverage = first.gaps
    pool.remove(first)
    while len(chosen) < n:
        candidate = min(pool, key=lambda m: (quality(merge(coverage, m.gaps)), quality(m.gaps)))
        coverage = merge(coverage, candidate.gaps)
        chosen.append(candidate)
        pool.remove(candidate)
    return chosen


def _separation(pair):
    a, b = pair
    # Profiles are already in relative-gap units. Compare missingness separately.
    miss = {f: [int((x is None) != (y is None)) for x, y in zip(a.gaps[f], b.gaps[f], strict=True)]
            for f in FAMILIES}
    diff = {f: [abs(x-y) if x is not None and y is not None else 0.0
                for x, y in zip(a.gaps[f], b.gaps[f], strict=True)] for f in FAMILIES}
    return fmean(fmean(v) for v in miss.values()), fmean(fmean(v) for v in diff.values())


def proposal(population, slot, rng):
    if not population:
        return "init", [], f"Create a constructive heuristic-design skill. Explore {SEEDS[slot % len(SEEDS)]}.\n{FORMAT}"
    if rng.random() < 0.5:
        pairs = list(combinations(population, 2))
        rng.shuffle(pairs)
        pairs.sort(key=_separation, reverse=True)
        pair = rng.choices(pairs, weights=[1/i for i in range(1, len(pairs)+1)])[0]
        return "CS", [m.id for m in pair], f"{CS}\n\nParent A:\n{pair[0].skill}\n\nParent B:\n{pair[1].skill}\n\n{FORMAT}"
    ranked = sorted(population, key=lambda m: quality(m.gaps))
    parent = rng.choices(ranked, weights=[1/i for i in range(1, len(ranked)+1)])[0]
    return "LS", [parent.id], f"{LS}\n\nParent:\n{parent.skill}\n\n{FORMAT}"


def report(profiles):
    """Score frozen skills on held-out instances. An uncovered family has no valid mean."""
    result = {}
    for f in FAMILIES:
        wins = []
        for column in zip(*(p[f] for p in profiles.values()), strict=True):
            valid = [(cost, key) for key, cost in zip(profiles, column) if cost is not None]
            value, key = min(valid) if valid else (None, None)
            wins.append({"gap": value, "winner": key})
        vals = [w["gap"] for w in wins]
        result[f] = {"instances": wins, "mean_gap": fmean(vals) if all(v is not None for v in vals) else None}
    means = [result[f]["mean_gap"] for f in FAMILIES]
    result["mean_gap"] = fmean(means) if all(v is not None for v in means) else None
    return result
