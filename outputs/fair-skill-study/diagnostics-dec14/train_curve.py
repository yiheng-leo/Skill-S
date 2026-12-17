"""Offline Skill-S training replay. No imports from the experiment runtime.
Run python3 -B train_curve.py to refresh train_curve.json, or use --check
to run the checks without writing. Only committed generation files count.
"""
from hashlib import sha256
from itertools import product
import json
from math import isfinite
from pathlib import Path
import shutil
from statistics import fmean as mean, stdev
import sys

D = Path(__file__).resolve().parent
Q = D / "outer"
STARTS = {"simple": 11, "minimal": 5, "A-strict": 5}
F = ("tsp", "cvrp", "bp")
EPS = 1e-9


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(p):
    return json.loads(p.read_text())


def digest(x):
    return sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load(seed, member, position):
    require(member["id"] == f"s{position+1:02d}" and member["slot"] == position, "candidate order")
    require(len(member["cache_tags"]) == 2, "need two draws")
    rows = []
    for d, key in enumerate(member["cache_tags"]):
        expected = f"impl/train/{seed}/{2*position+d:03d}/{digest(member['skill'])[:24]}"
        require(key == expected, "wrong implementation key")
        r = read(D / (key+".json"))
        require(r["skill"] == member["skill"] and r["tag"] == key, key)
        require(len(r["design"]) == 84 and len(r["selection"]) == 36, "case counts")
        row = r["design"] + r["selection"]
        require(all(isfinite(v) and v >= -100 for v in row), "invalid score")
        rows.append(row)
    return rows


def coverage(rows):
    # rows[member][independent search][case]. All cases are interleaved by family.
    best = [max(v) for v in zip(*(map(mean, zip(*draws)) for draws in rows))]
    design, selection = mean(best[:84]), mean(best[84:])
    return dict(design=design, selection=selection, balanced=(design+selection)/2,
                pooled=mean(best), selection_by_problem={f: mean(best[84+i::3]) for i, f in enumerate(F)})


def selector(rows):
    # Independent implementation of paired_train.merit + stable_choice.swapped.
    def balanced(v):
        return (mean(v[:84]) + mean(v[84:]))/2
    conservative = balanced([max(.75*mean(x)+.25*min(x) for x in row)
                             for row in zip(*(zip(*pair) for pair in rows))])
    scores = []
    for show in product((0, 1), repeat=len(rows)):
        per_case = []
        for j in range(120):
            top = max(r[k][j] for r, k in zip(rows, show))
            per_case.append(mean(r[1-k][j] for r, k in zip(rows, show) if r[k][j] >= top-EPS))
        scores.append(balanced(per_case))
    return dict(merit=(conservative+mean(scores))/2, conservative=conservative, swap=mean(scores),
                invalid_design_members=sum(any(-100 in r[:84] for r in pair) for pair in rows))


def noise(rows):
    abs_diff = [[abs(x-y) for x, y in zip(a, b)] for a, b in rows]
    gaps = [abs(mean(a[84+i::3])-mean(b[84+i::3])) for a, b in rows for i in range(3)]
    return dict(design_mae=mean(mean(v[:84]) for v in abs_diff),
                selection_mae=mean(mean(v[84:]) for v in abs_diff),
                same_selection_vector=sum(not any(v[84+i::3]) for v in abs_diff for i in range(3)),
                mean_gap_gt_one=sum(x > 1 for x in gaps), comparisons=len(gaps),
                max_mean_gap=max(gaps), invalid_scores=sum(r.count(-100) for pair in rows for r in pair))


def replay(seed, start, initial):
    path = Q / "runs" / str(seed) / start / "set"
    curves, entries, texts, prior = [], {}, {}, []
    for g in range(STARTS[start]+1):
        p = path / f"g{g}.json"
        if not p.exists():
            break
        snap = read(p)
        require(snap["generation"] == g and snap["budget"] == 6*(g+1) and len(snap["members"]) == 3, str(p))
        new = []
        for j, m in enumerate(snap["members"]):
            mid = m["id"]
            require(mid not in entries and (g == 0 or set(m["parents"]) <= set(prior)), "lineage")
            entries[mid] = load(seed, m, g*3+j)
            texts[mid] = m["skill"]
            new.append(mid)
        require(texts["s01"] == initial, "changed starter")
        ids = snap["ids"]
        require(len(set(ids)) == len(ids) == 3 and set(ids) <= set(prior+new), "candidate pool")
        require([texts[i] for i in ids] == snap["texts"], "selected texts")
        core = [i for i in ids if i not in snap["filler_ids"]]
        require(len(core) == len(set(snap["texts"])) == snap["distinct_count"], "duplicate count")
        team = [entries[i] for i in core]
        data = {**coverage(team), **selector(team)}
        require(all(abs(data[k]-snap[k]) <= EPS for k in ("merit", "design", "selection")), "score mismatch")
        require(noise(team)["invalid_scores"] == snap["invalid"], "failure count")
        accepted = [i for i in core if i in new]
        current = set(snap["texts"])
        curves.append(dict(generation=g, budget=snap["budget"], ids=ids, distinct=len(core),
                           fillers=snap["filler_ids"], core=data,
                           all_three=coverage([entries[i] for i in ids]),
                           new_ids_selected=accepted, turnover=len(current-{texts[i] for i in prior}) if g else None,
                           new_texts_seen_total=len(set(texts.values())),
                           ops=[m["operator"] for m in snap["members"]],
                           selected_noise=noise(team), proposed_noise=noise([entries[i] for i in new])))
        prior = ids
    expected = STARTS[start]
    last = len(curves)-1
    changes = {}
    for a, b in ((0, 5), (5, 11)):
        if last < b:
            continue
        window = curves[a+1:b+1]
        changes[f"g{a}_to_g{b}"] = {
            "delta": {k: curves[b]["core"][k]-curves[a]["core"][k]
                      for k in ("merit", "design", "selection", "balanced", "pooled", "swap")},
            "delta_three_selection": curves[b]["all_three"]["selection"]-curves[a]["all_three"]["selection"],
            "turnover": sum(d["turnover"] for d in window),
            "rounds_with_new_text": sum(d["turnover"] > 0 for d in window),
            "selection_improved_at": [g for g in range(a+1, b+1)
                                      if curves[g]["core"]["selection"] > curves[g-1]["core"]["selection"]+EPS]}
    return dict(status="complete" if last == expected else "partial" if last >= 0 else "pending",
                last_generation=last if last >= 0 else None, planned_generation=expected, rounds=curves, changes=changes)


def summary(runs, transition):
    pairs = {s: d["changes"][transition] for s, d in runs.items() if transition in d["changes"]}
    if not pairs:
        return {"paired_seeds": []}
    delta = {}
    for k in ("merit", "design", "selection", "balanced", "swap"):
        x = [d["delta"][k] for d in pairs.values()]
        delta[k] = dict(mean=mean(x), sd=stdev(x) if len(x)>1 else None,
                        wins=sum(v>EPS for v in x), losses=sum(v< -EPS for v in x))
    return dict(paired_seeds=list(pairs), delta=delta)


def main():
    require(shutil.disk_usage(D).free >= 40.25*2**30, "storage guard")
    # Zero disagreement, known weighted score, and reversed replicate controls.
    z = [0.0]*120
    a = [[z, z], [[2.0]*120, [-2.0]*120]]
    require(coverage(a)["selection"] == 0 and selector(a)["merit"] == -.5, "swap check")
    require(noise(a)["mean_gap_gt_one"] == 3 and noise(a)["selection_mae"] == 2, "noise check")
    require(coverage([[[1]*84+[3]*36]*2])["balanced"] == 2, "split weighting")
    plan = read(Q / "manifest.json")
    require(sha256((D/"set_train.py").read_bytes()).hexdigest() == plan["files"]["set_train.py"], "trainer")
    runs = {init: {s: replay(s, init, plan["starting"][init]) for s in plan["seeds"]} for init in STARTS}
    result = dict(runs=runs, matched={init: {k: summary(r, k) for k in ("g0_to_g5", "g5_to_g11")}
                                     for init, r in runs.items()},
                  notes=["Training evidence only. No test or fresh readout results. Rerun to include later checkpoints.",
                         "G0 includes a common starter plus two charged edits. Each subsequent round adds three candidates and six independent searches.",
                         "Core excludes filler duplicates, as the selector does. All_three counts each paid retained slot, even duplicated texts.",
                         "Design and selection average the two searches per skill per case, then take the highest skill score and average over 84 or 36 cases. Balanced gives both splits half the weight. Pooled weights cases equally.",
                         "Actual survival first minimizes members with invalid design scores. Merit averages conservative coverage and swapped-draw coverage. These training values are reused for survivors. A change in displayed score is not guaranteed.",
                         "Turnover counts distinct newly retained texts relative to the previous round. New IDs exclude fillers.",
                         "MAE is the mean absolute difference in case scores between the two searches. same_selection_vector and mean_gap_gt_one count member-problem pairs over 12 selection cases. Invalid scores keep the -100 penalty.",
                         "Only complete generation files contribute to curves. Changes pair the same run at both endpoints. SD is across seeds. Pending endpoints are not zero."])
    if "--check" not in sys.argv:
        (D / "train_curve.json").write_text(json.dumps(result, indent=1, allow_nan=False)+"\n")
    for init, batch in runs.items():
        for s, r in batch.items():
            if r["rounds"]:
                print(init, s, "through g", r["last_generation"],
                      [round(d["core"]["selection"], 3) for d in r["rounds"]])


if __name__ == "__main__":
    main()
