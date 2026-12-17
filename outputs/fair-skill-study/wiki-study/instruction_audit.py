"""Offline outcome audit for instruction_probe.py, over design cases only.

Usage: python3 -B instruction_audit.py
No model or training framework imports. Generated programs are hashed as strings;
their execution costs come from the experiment's existing WASI score cache.
"""
from collections import defaultdict
from hashlib import sha256
from importlib import util
from itertools import product
import json
import math
from pathlib import Path
from statistics import fmean, mean


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "instruction-cost-audit.json"
EVALUATOR = Path(__file__).resolve().parents[3] / 'src/skill_s/evaluation.py'
POLICIES = ("complete", "weighted")
LEVELS = ("short", "detailed", "checks", "contract")
FAMILIES = ("tsp", "cvrp", "bp")
TARGET_TOLERANCE = 1e-8


def read(path):
    return json.loads(path.read_text())


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def packing(weighted):
    def score(item, bins):
        def rank(i):
            left = bins[i] - item
            largest = 0
            if weighted:
                remaining = sorted([0, *bins[:i], left, *bins[i+1:]])
                largest = max(b-a for a, b in zip(remaining, remaining[1:]))
            return largest, left, i
        chosen = min(range(len(bins)-1), key=rank, default=0)
        return [int(i == chosen) for i in range(len(bins))]
    return score


def routing(weighted, *, incremental=False):
    def choose(current, origin, visible, *args):
        dist = args[-1]
        limited = len(args) == 3
        if limited:
            capacity, demand, _ = args
            if current != origin:
                return min(visible, key=lambda i: (dist[current][i], i))

        def simulate(first):
            pending = set(visible)
            pending.remove(first)
            at = first
            if limited:
                left = capacity - demand[first]
            edges = [dist[current][first]] * (2 if weighted else 1)
            while pending:
                available = [i for i in pending if not limited or demand[i] <= left]
                if not available:
                    assert limited and at != origin
                    edges.append(dist[at][origin])
                    at, left = origin, capacity
                    continue
                nxt = min(available, key=lambda i: (dist[at][i], i))
                edges.append(dist[at][nxt])
                if limited:
                    left -= demand[nxt]
                pending.remove(nxt)
                at = nxt
            edges.append(dist[at][origin])
            if incremental:
                cost = 0.0
                for edge in edges:
                    cost += edge
                return cost, first
            # Accurate summation preserves equal costs for permuted edge lists.
            return math.fsum(edges), first
        return min(map(simulate, visible))[1]
    return choose


def same(a, b):
    return a is not None and abs(a-b) <= TARGET_TOLERANCE


def targets(plan):
    design = read(ROOT / "instances.json")["design"]
    assert digest(design) == plan["design"]
    spec = util.spec_from_file_location("trusted_objectives", EVALUATOR)
    evaluator = util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    cases, targets = {}, {}
    for i, family in enumerate(FAMILIES):
        batch = cases[family] = design[i::3]
        assert len(batch) == 28 and all(c["family"] == family for c in batch)
        refs = [evaluator.reference_cost(c) for c in batch]
        targets[family] = dict(ids=[c["id"] for c in batch], reference=refs)
        for policy in POLICIES:
            rule = (packing if family == "bp" else routing)(policy == "weighted")
            costs = [evaluator.objective(c, rule) for c in batch]
            targets[family][policy] = costs
            incremental = (costs if family == "bp" else [
                evaluator.objective(c, routing(policy == "weighted", incremental=True))
                for c in batch])
            targets[family][policy+"_running_sum"] = incremental
            targets[family][policy+"_mean_score"] = fmean(
                100*(a/b-1) for a, b in zip(refs, costs, strict=True))
        targets[family]["distinct"] = [
            not same(a, b) for a, b in zip(targets[family]["complete"],
                                          targets[family]["weighted"], strict=True)]
    assert targets["bp"]["complete"] == targets["bp"]["reference"]
    assert sum(targets["bp"]["weighted"]) == 674
    return cases, targets


def observed(trial, family, cases, refs):
    key = digest([trial["source"], "design", family, cases])
    cache = read(ROOT / "scores" / (key + ".json"))
    assert cache["scores"] == trial["design"]
    costs = [r.get("cost") for r in cache["raw"]]
    for cost, ref, score in zip(costs, refs, trial["design"], strict=True):
        if cost is None:
            assert score == -100
        else:
            assert cost > 0 and math.isfinite(cost) and same(100*(ref/cost-1), score)
    return costs, key


def collect(plan, cases, truth):
    rows, missing = [], []
    for policy, level, rep in product(POLICIES, LEVELS, plan["repetitions"]):
        tag = f"fair-instruct/{policy}/{level}/{rep}"
        path = ROOT / "records" / (tag + ".json")
        if not path.exists():
            missing.append(tag)
            continue
        doc = read(path)
        assert doc["tag"] == tag and doc["mode"] == "sequential"
        assert doc["skill"] == plan["texts"][policy][level]
        assert doc["signature"] == digest([tag, doc["skill"], "sequential"])
        for family in FAMILIES:
            batch = doc["trials"][family]
            assert [t["iteration"] for t in batch] == [1, 2]
            chosen = max(batch, key=lambda t: (-t["design"].count(-100), mean(t["design"])))
            assert chosen["iteration"] == doc["selected"][family]
            targets = truth[family]
            for t in batch:
                costs, key = observed(t, family, cases[family], targets["reference"])
                match = [same(a, b) for a, b in zip(costs, targets[policy], strict=True)]
                running_match = [same(a, b) for a, b in zip(
                    costs, targets[policy+"_running_sum"], strict=True)]
                rows.append(dict(policy=policy, level=level, rep=rep, family=family,
                                 draft="H"+str(t["iteration"]), retained=t is chosen,
                                 cache_key=key, costs=costs, match=match,
                                 running_sum_match=running_match))
    return rows, missing


def summarize(rows, truth):
    # A program is one family, one draw, one version. Retained is a separate
    # view of H1/H2 and is never pooled into the two-draft totals.
    groups = defaultdict(list)
    for r in rows:
        drafts = [r["draft"], "both"] + (["retained"] if r["retained"] else [])
        for key in product(("all", r["policy"]), ("all", r["level"]),
                           ("all", r["family"]), drafts):
            groups["/".join(key)].append(r)
    out = {}
    for name, group in sorted(groups.items()):
        n, exact, valid, discriminating, matched, valid_d = 0, 0, 0, 0, 0, 0
        for r in group:
            diff = truth[r["family"]]["distinct"]
            for ok, cost, distinct in zip(r["match"], r["costs"], diff, strict=True):
                n += 1
                exact += ok
                valid += cost is not None
                discriminating += distinct
                matched += distinct and ok
                valid_d += distinct and cost is not None
        out[name] = dict(programs=len(group),
                         match_all_28=sum(all(r["match"]) for r in group),
                         running_sum_matches=sum(sum(r["running_sum_match"]) for r in group),
                         running_sum_match_all_28=sum(all(r["running_sum_match"]) for r in group),
                         valid_all_28=sum(None not in r["costs"] for r in group),
                         cases=n, valid=valid, matches=exact, fraction=exact/n,
                         fraction_valid=exact/valid if valid else None,
                         distinct_cases=discriminating, distinct_valid=valid_d,
                         distinct_matches=matched,
                         distinct_fraction=matched/discriminating if discriminating else None)
    return out


def main():
    plan = read(HERE / "detail" / "plan.json")
    assert plan["repetitions"] == list(range(1, 6))
    for w,t in read(HERE/"detail"/"contract.json").items():plan["texts"][w]["contract"]=t
    cases, truth = targets(plan)
    rows, missing = collect(plan, cases, truth)
    summary = summarize(rows, truth)
    completed = 40 - len(missing)
    assert len(rows) == completed * 6
    output = dict(
        plan_digest=digest(plan), design_digest=plan["design"], completed=completed,
        expected=40, missing=missing, complete=not missing,
        interpretation=[
            "Each row compares one generated program's 28 cached design costs against a handwritten implementation. No generated code is executed. Array order is targets[family].ids.",
            "Absolute cost tolerance 1e-8. Match requires equal bin count or equal route length within tolerance. Null costs are execution errors and count as nonmatches, excluded only from fraction_valid.",
            "Same cost need not mean the same decisions or implementation. Different results may also reflect a different interpretation of an ambiguous instruction or floating point tie-breaking. Targets use math.fsum and smallest index for ties.",
            "The separate running_sum fields compare with the same policy using ordinary incremental addition instead of math.fsum. This is a numerical sensitivity check. Neither target is chosen by matching the generated code.",
            "Distinct cases are the subset where the two intended policies give different costs. Other cases cannot distinguish those policies by cost alone. A match does not show causation or generalization.",
            "Each repeat uses the same cases. H2 receives H1 and feedback. Retained uses design data to choose between them. Repeated outcomes are correlated. Incomplete summaries pool only finished records and may be unbalanced.",
            "Summary keys are policy/level/family/draft. 'both' pools H1 and H2 once; 'retained' reports only the chosen draft per family. All figures are descriptive, on training data only.",
        ], targets=truth, summary=summary, programs=rows)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    tmp.replace(OUT)
    print(f"{completed}/40 completed records. Output: {OUT}")
    for family in FAMILIES:
        print(family, "distinguishable cases", sum(truth[family]["distinct"]), "/28")
    for level, draft in product((*LEVELS, "all"), ("H1", "H2", "retained")):
        s = summary.get(f"all/{level}/all/{draft}")
        if s:
            print(level, draft, "matches", s["matches"], "/", s["cases"],
                  "all 28", s["match_all_28"], "/", s["programs"],
                  "distinct", s["distinct_matches"], "/", s["distinct_cases"])


if __name__ == "__main__":
    main()
