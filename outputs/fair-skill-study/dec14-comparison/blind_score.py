"""Evaluate precommitted choices against the Skill-S three-draw test panel.

Each summary scores every case once. Accuracy and chance accuracy are fractions.
Undefined conditional means are None (JSON null). Ties use the 1e-9 tolerance
from the original study. Fully tied cases are included in overall accuracy but
excluded from actionable accuracy. A two-way tie for first is actionable because
the router can still choose the inferior third skill.

The oracle and fixed policy are hindsight benchmarks. The fixed policy chooses
one skill per family, using that family's 40-case means. Random is the expected
score of choosing a skill uniformly, without Monte Carlo noise. All three use
exactly the same score table as the blind policy, including failure penalties.
"""

from math import isfinite
from statistics import fmean

FAMILIES = ("tsp", "cvrp", "bp")
SKILLS = range(3)
N = 40
TOL = 1e-9


def _mean_or_none(rows, key):
    return fmean(row[key] for row in rows) if rows else None


def _summarize(rows):
    actionable = [r for r in rows if len(r["winners"]) < len(SKILLS)]
    single = [r for r in rows if len(r["winners"]) == 1]
    count = len(rows)
    routed = fmean(r["selected"] for r in rows)
    fixed = fmean(r["fixed"] for r in rows)
    oracle = fmean(r["oracle"] for r in rows)
    random = fmean(r["random"] for r in rows)
    return {
        "count": count,
        "routed": routed,
        "oracle": oracle,
        "fixed": fixed,
        "random": random,
        "regret": fmean(r["regret"] for r in rows),
        "vs_fixed": routed - fixed,
        "vs_random": routed - random,
        "oracle_vs_fixed": oracle - fixed,
        "accuracy": fmean(r["hit"] for r in rows),
        "random_accuracy": fmean(len(r["winners"]) / 3 for r in rows),
        "correct_count": sum(r["hit"] for r in rows),
        "actionable_count": len(actionable),
        "actionable_pct": 100 * len(actionable) / count,
        "actionable_accuracy": _mean_or_none(actionable, "hit"),
        "actionable_random_accuracy": (
            fmean(len(r["winners"]) / 3 for r in actionable) if actionable else None
        ),
        "actionable_regret": _mean_or_none(actionable, "regret"),
        "single_winner_count": len(single),
        "single_winner_accuracy": _mean_or_none(single, "hit"),
        "all_tied_count": count - len(actionable),
        "two_way_tie_count": len(actionable) - len(single),
        "pick_counts": [sum(r["pick"] == s for r in rows) for s in SKILLS],
        "wins_vs_fixed": sum(r["selected"] > r["fixed"] + TOL for r in rows),
        "losses_vs_fixed": sum(r["selected"] < r["fixed"] - TOL for r in rows),
        "selected_failed_draws": sum(r["selected_failed_draws"] for r in rows),
    }


def metrics(scores, picks):
    """Inputs are [skill][draw][instance] and 120 zero-based skill indices.

    Indices into scores and picks are zero-based. Family-local instance numbers
    are one-based to match the figures. Do not use scores to produce picks.
    """
    if (len(scores) != 3 or any(len(skill) != 3 for skill in scores)
            or any(len(draw) != 3 * N for skill in scores for draw in skill)):
        raise ValueError("scores must have shape [3 skills][3 draws][120 cases]")
    if len(picks) != 3 * N or any(type(p) is not int or p not in SKILLS for p in picks):
        raise ValueError("picks must contain 120 integers in {0, 1, 2}")
    if any(type(x) not in (float, int) or not isfinite(x)
           for skill in scores for draw in skill for x in draw):
        raise ValueError("every score must be a finite number")

    out, cases = {}, []
    for j, family in enumerate(FAMILIES):
        indices = range(j * N, (j + 1) * N)
        means = [[fmean(d[i] for d in scores[s]) for s in SKILLS] for i in indices]
        skill_means = [fmean(row[s] for row in means) for s in SKILLS]
        fixed_pick = max(SKILLS, key=skill_means.__getitem__)
        rows = []
        for i, values in zip(indices, means):
            pick = picks[i]
            best = max(values)
            winners = [s for s in SKILLS if best - values[s] <= TOL]
            rows.append({
                "index": i,
                "family": family,
                "instance": i % N + 1,
                "scores": values,
                "pick": pick,
                "selected": values[pick],
                "oracle": best,
                "fixed_pick": fixed_pick,
                "fixed": values[fixed_pick],
                "random": fmean(values),
                "winners": winners,
                "hit": pick in winners,
                "regret": best - values[pick],
                "selected_failed_draws": sum(d[i] == -100 for d in scores[pick]),
            })
        out[family] = dict(_summarize(rows), fixed_pick=fixed_pick, skill_means=skill_means)
        cases.extend(rows)
    out["overall"] = _summarize(cases)
    out["cases"] = cases
    return out
