"""Offline replay. Standard library only. Usage: python3 -B archive_noise.py
Reads trusted JSON receipts. No network, model calls or generated code execution.
"""
import ast
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from math import isfinite, sqrt
import os
from pathlib import Path
import shutil
from statistics import fmean, stdev, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / "lace-rounds-v1"
SEEDS = (701, 702, 703, 801, 802, 803)
F = ("tsp", "cvrp", "bp")
SK = "ABC"
PAIRS = tuple(combinations(range(3), 2))
BUDGETS = (1, 2, 3, 5, 9)
EPS = 1e-9


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def guard():
    if shutil.disk_usage(HERE).free < 40 * 2**30:
        raise SystemExit("Less than 40 GiB free, stopping.")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(text):
    return sha256(json.dumps(text, ensure_ascii=False).encode()).hexdigest()


def load_starters():
    teams = read(BASE / "frozen.json")["teams"]
    scores = read(BASE / "scores.json")
    cases = read(BASE / "instances.json")["cases"]
    selection = read(ROOT / "instances.json")["selection"]
    check([q["family"] for q in selection] == list(F)*12, "wrong selection order")
    check([q["family"] for q in cases] == [f for f in F for _ in range(40)], "wrong test order")
    check(scores["ids"] == [q["id"] for q in cases], "test IDs")
    texts = teams[str(SEEDS[0])]["texts"]["initial"]
    check(len(set(texts)) == len(texts) == 3, "starter texts")
    tags, requests = set(), set()
    b_tsp = []
    # A repeat index is (seed, draw number). Each index has all three skills.
    panel = {}
    for s in SEEDS:
        team = teams[str(s)]
        check(team["texts"]["initial"] == texts, "starter drift")
        for r in range(3):
            panel[s, r] = []
            for k, text in enumerate(texts):
                tag = team["tags"]["initial"][k][r]
                check(tag == f"lace-rounds-v1-test/{s}/{k}/{r+1}/{digest(text)[:24]}", tag)
                tags.add(tag)
                rec = read(ROOT / "records" / (tag + ".json"))
                test = scores["rows"][tag]
                check(rec["tag"] == tag and rec["skill"] == text and rec["mode"] == "sequential", tag)
                check(len(rec["selection"]) == 36 and len(test["scores"]) == 120, tag)
                for f in F:
                    check(test["code"][f] == digest(rec["sources"][f]), "test code mismatch")
                    check(len(rec["trials"][f]) == 2, "wrong depth")
                    for j in (1, 2):
                        req = read(ROOT / "calls" / tag / "inner" / f / f"{j}.json")["request"]
                        requests.add(req["seed"])
                a, b = rec["selection"], test["scores"]
                check(all(isfinite(v) and v >= -100 for v in a + b), "score")
                if k == 1:
                    check("With no demands argument always skip this guard" in text, "starter B changed")
                    syntax = ast.parse(rec["sources"]["tsp"])
                    at_depot = any(
                        isinstance(node, ast.If) and ast.unparse(node.test) == "current == depot"
                        for node in ast.walk(syntax))
                    b_tsp.append(dict(tag=tag, retained_draft=rec["selected"]["tsp"],
                                      depot_condition=at_depot, selection=fmean(a[0::3]),
                                      test=fmean(b[:40])))
                panel[s, r].append({
                    "selection": [a[idx::3] for idx in range(3)],
                    "test": [b[idx*40:idx*40+40] for idx in range(3)]})
    check(len(tags) == 54 and len(requests) == 324, "unexpected search reuse")
    return panel, dict(searches=len(tags), distinct_request_seeds=len(requests), b_tsp=b_tsp,
                       starter_sha256_json=[digest(x) for x in texts])


def summarize(panel):
    out = {}
    for stage in ("selection", "test"):
        out[stage] = {}
        for j, f in enumerate(F):
            out[stage][f] = {}
            for i, name in enumerate(SK):
                rows = [panel[k][i][stage][j] for k in panel]
                vals = list(map(fmean, rows))
                out[stage][f][name] = dict(
                    mean=fmean(vals), sd=stdev(vals), low=min(vals), high=max(vals),
                    unique_vectors=len(set(tuple(row) for row in rows)),
                    mean_counts=dict(Counter(f"{v:.3f}" for v in vals)),
                    failures=sum(x == -100 for row in rows for x in row))
    return out


def winners(values):
    return [j for j, v in enumerate(values) if v >= max(values)-EPS]


def evaluate_decision(est, ref):
    # Compare three skills or three pairs. Give fractional credit for estimator ties.
    selected = winners(est)
    hit = fmean(j in winners(ref) for j in selected)
    value = fmean(ref[j] for j in selected)
    credit = []
    for a, b in PAIRS:
        u, v = est[a] - est[b], ref[a] - ref[b]
        if abs(v) > EPS:
            credit.append(0.5 if abs(u) <= EPS else float(u*v > 0))
    check(credit, "All three targets tied, review the agreement metric")
    return dict(hit=hit, score=value, regret=max(ref)-value, order=fmean(credit),
                mse=fmean((e-y)**2 for e, y in zip(est, ref)))


def pair_scores(rows):
    # All 36 selection or 120 test cases. Average over repeats before taking case maxima.
    profiles = [[fmean(vals) for vals in zip(*(row[i] for row in rows))] for i in range(3)]
    return [fmean(map(max, zip(profiles[i], profiles[j]))) for i, j in PAIRS]


def avg(entries):
    return {k: fmean(x[k] for x in entries) for k in entries[0]}


def replay(panel):
    # Blocks overlap across splits. Never pool a seed into both sides of one comparison.
    means = {k: [[fmean(vals) for vals in row["selection"]] for row in x] for k, x in panel.items()}
    flat = {(k, split): [[v for family in row[split] for v in family] for row in x]
            for k, x in panel.items() for split in ("selection", "test")}
    folds = {}
    for active in combinations(SEEDS, 3):
        guard()
        left = [k for k in panel if k[0] in active]
        right = [k for k in panel if k[0] not in active]
        check(len(left) == len(right) == 9 and not ({k[0] for k in left} & {k[0] for k in right}), "leak")
        ref = {}
        for split in ("selection", "test"):
            ref[split] = {f: [fmean(fmean(panel[k][i][split][j]) for k in right) for i in range(3)]
                          for j, f in enumerate(F)}
            ref[split]["pair"] = pair_scores([flat[k, split] for k in right])
        batch = {}
        for r in BUDGETS:
            out = {method: {split: {f: [] for f in types} for split in ref}
                   for method, types in (("mean", (*F, "pair")), ("median", F))}
            for subset in combinations(left, r):
                est = {"mean": {}, "median": {}}
                for j, f in enumerate(F):
                    vals = [[means[k][i][j] for k in subset] for i in range(3)]
                    est["mean"][f] = list(map(fmean, vals))
                    est["median"][f] = list(map(median, vals))
                est["mean"]["pair"] = pair_scores([flat[k, "selection"] for k in subset])
                for method in out:
                    for split in ref:
                        for f in out[method][split]:
                            out[method][split][f].append(evaluate_decision(est[method][f], ref[split][f]))
            def reduce(data):
                d = {f: avg(rows) for f, rows in data.items()}
                d["macro"] = avg([d[f] for f in F])
                return d
            batch[r] = {m: {sp: reduce(rows) for sp, rows in both.items()} for m, both in out.items()}
        folds[",".join(map(str, active))] = batch
    total = {}
    for r in BUDGETS:
        total[r] = {}
        for method in ("mean", "median"):
            total[r][method] = {}
            for stage in ("selection", "test"):
                row = {}
                for f in (*F, "macro", *(("pair",) if method == "mean" else ())):
                    samples = [b[r][method][stage][f] for b in folds.values()]
                    values = avg(samples)
                    values["rmse"] = sqrt(values.pop("mse"))
                    row[f] = values
                total[r][method][stage] = row
    # For R <= 2 the median equals the mean.
    for r in (1, 2):
        for stage in ("selection", "test"):
            for f in F:
                for name, x in total[r]["mean"][stage][f].items():
                    check(abs(x - total[r]["median"][stage][f][name]) < EPS, "reduction mismatch")
    # Keep only enough per-fold values to audit sensitivity. No inferential p-values.
    detail = {k: {r: {m: [b[r][m]["test"]["tsp"][q] for q in ("hit", "regret", "score")]
                      for m in ("mean", "median")} for r in BUDGETS} for k, b in folds.items()}
    return total, detail


def main_archive():
    # Separate descriptive evidence from the 6 matched Skill-S Full training histories.
    table = {f: Counter() for f in F}
    strict = 0
    for s in SEEDS:
        guard()
        members = read(BASE / "history" / str(s) / "joint" / "g5.json")["members"]
        check(len(members) == 18, "candidate count")
        for m in members:
            strict += "faithfully even on revisions" in m["skill"]
            records = [read(ROOT / "records" / (tag+".json")) for tag in m["tags"]]
            check(len(records) == 2 and all(x["skill"] == m["skill"] for x in records), "training records")
            for j, f in enumerate(F):
                c = table[f]
                x, y = [r["selection"][j::3] for r in records]
                check(len(x) == len(y) == 12, "selection case count")
                c["repeat_pairs"] += 1
                c["same_selection_vector"] += x == y
                gap = abs(fmean(x) - fmean(y))
                c["gap_gt_1"] += gap > 1
                c["both_valid"] += min(x+y) > -100
                c["both_valid_gap_gt_1"] += gap > 1 and min(x+y) > -100
                for rec in records:
                    a, b = rec["trials"][f]
                    check(len(a["design"]) == len(b["design"]) == 28, "design case count")
                    c["draft_pairs"] += 1
                    c["same_source"] += a["source"] == b["source"]
                    c["same_design_vector"] += a["design"] == b["design"]
                    c["draft2_kept"] += rec["selected"][f] == 2
                    if min(a["design"]+b["design"]) > -100:
                        diff = fmean(b["design"]) - fmean(a["design"])
                        c["clean_pairs"] += 1
                        c["better" if diff > EPS else "worse" if diff < -EPS else "tied"] += 1
                    elif rec["selected"][f] == 2 and min(b["design"]) > -100:
                        c["repair"] += 1
    table["all"] = sum(table.values(), Counter())
    return dict(faithful_instruction_slots=strict, counts=table)


def report(d):
    full = d["actual_training"]["counts"]["all"]
    curve = d["curve"]
    def row(r, m):
        c = curve[r][m]
        a, t = c["selection"]["tsp"], c["test"]["tsp"]
        return (f"| {r} | {m} | {a['rmse']:.3f} | {a['order']:.1%} | {t['hit']:.1%} | "
                f"{t['regret']:.3f} | {c['test']['macro']['score']:.3f} |")
    rows = "\n".join(row(r, m) for m in ("mean", "median") for r in BUDGETS if m == "mean" or r > 2)
    p = d["spread"]["selection"]
    variation = "\n".join(f"| {label} | "+" | ".join(f"{p[f][s]['sd']:.3f}" for s in SK)+" |"
                          for f, label in zip(F, ("TSP", "CVRP", "Bin packing")))
    b_low, b_high = sorted(p["tsp"]["B"]["mean_counts"].items(), key=lambda x: float(x[0]))
    check(all(row["depot_condition"] == (f"{row['selection']:.3f}" == b_low[0])
              for row in d["audit"]["b_tsp"]), "review the post-hoc example")
    pairs = ", ".join(f"R={r} {curve[r]['mean']['test']['pair']['regret']:.3f}" for r in BUDGETS)
    return f"""# How reliable is a skill score?

An offline replay of the **three unchanged starting skills**. No model calls. R counts independent searches per skill. Each search has two drafts per problem, with the better valid draft chosen on 28 design cases.

## How much does the score move?

Each entry is the sample standard deviation of the 18 search means on the same 12 selection cases. Larger numbers mean the score varies more across searches.

| Problem | A | B | C |
|---|---:|---:|---:|
{variation}

Skill B on TSP produced **{b_high[0]} points {b_high[1]} times and {b_low[0]} points {b_low[1]} times**. All 18 searches returned valid scores. On CVRP each starter reproduced its own score vector on every search.

In both low-scoring TSP programs (701 draw 1 and 802 draw 3), the agent simulated the future route only at the depot and otherwise used nearest neighbour. B specifies this restriction only for problems with demands. Both programs included `if current == depot`, absent from the other 16. This is a post-hoc example of a specific instruction error. It cannot explain all search variation.

## Can we identify a good skill with fewer repeats?

Split six seed IDs into two groups of three. Use R of nine searches per skill on one side to pick one skill per problem using its 12 selection cases. Check that choice against the **other nine searches**, using both the same selection cases and 40 separate test cases per problem. Average every subset and all 20 directed splits. No seed crosses sides within a split.

| R | Rule | TSP score error | TSP rank match | TSP test winner | TSP test loss | All problems test score |
|---:|---|---:|---:|---:|---:|---:|
{rows}

- Score error is RMSE against the other nine searches on the same selection cases. Rank match compares each pair of skills there, excluding reference ties and counting predicted ties as half.
- Test winner is how often the chosen skill tops the other side's test scores. Test loss is the average gap from that winner, in points. Tied predictions split credit. The last column averages the three problem scores.
- The mean estimates expected score. The median ranks skills by a typical search and can overlook rare bad outcomes. Both rules are judged against held-out **means**. With one or two observations they coincide.

**Interpretation.** More repeats reduced average TSP score error on the same cases. Choosing a single winner for other cases and other seeds did not improve consistently. Rare poor searches cluster in a few seed IDs. A seed with a rare bad search on one side cannot also appear on the other. This small replay cannot identify the best repeat count. Compare the median with the mean prospectively and keep reporting failures.

**Set check.** Try retaining two of three starters. Choose the pair with the highest selection score after taking each case's best member, averaging repeats before the maximum. Mean test loss to the best pair in hindsight was {pairs}. This small proxy differs from the full outer selector.

## What actually happened during Skill-S Full training?

Across {full['draft_pairs']} draft pairs, {full['same_design_vector']} had identical scores on all 28 design cases. Only {full['same_source']} had identical code. The second draft survived {full['draft2_kept']} times, including {full['repair']} repairs. All {d['actual_training']['faithful_instruction_slots']} candidate slots retained a requirement to follow pseudocode faithfully during revisions. For the same skill and problem, two separate searches differed by over one point on average on the 12 selection cases in {full['gap_gt_1']}/{full['repeat_pairs']} comparisons, or {full['both_valid_gap_gt_1']}/{full['both_valid']} with errors excluded.

**Limits.** One reused panel, fixed skill positions, six seed IDs and three starting texts. The splits overlap. Nine held-out searches are a noisy reference. New code was generated separately from training, but the same 28 design cases guided both sides. These checks cannot establish an optimal R for trained skills or an optimal draft depth. No test scores enter the selection rule.

Reproduce with `python3 -B archive_noise.py` in this directory. The JSON includes all family results and per-split TSP checks.
"""


def main():
    guard()
    try:
        os.nice(8)
    except PermissionError:
        pass  # Some sandboxes disable process-priority adjustment.
    panel, audit = load_starters()
    curve, detail = replay(panel)
    out = dict(audit=audit, seeds=SEEDS, budgets=BUDGETS, spread=summarize(panel), curve=curve,
               split_tsp_test_hit_regret_score=detail, actual_training=main_archive(),
               notes=["Selection and test compare different search seed IDs.",
                      "Each split key lists selection-side seed IDs. Remaining IDs are for measurement.",
                      "Each family row compares one fixed skill per family. Macro averages the three.",
                      "Pair compares best two out of three by mean per-instance maximum after repeat averaging.",
                      "RMSE compares estimates to the nine held-out means. Split results overlap."])
    md = report(out)
    guard()
    (HERE / "archive_noise.json").write_text(json.dumps(out, ensure_ascii=False, allow_nan=False, indent=1)+"\n")
    (HERE / "archive_noise.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
