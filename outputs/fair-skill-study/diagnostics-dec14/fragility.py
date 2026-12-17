"""Read-only audit of logged training and readouts. No model or evaluator imports.

python3 -B fragility.py             # replace fragility.json only
python3 -B fragility.py --check     # synthetic controls plus current logs, no writes
"""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import fmean
import json
import math
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from outer_summary import D, Q, F, GROUPS, guard, read, digest, check, metrics


def maybe(path, default=None):
    return read(path) if path.exists() else default


def parity(values):
    """One implementation, one problem. Zero means exact reference parity."""
    check(values and all(math.isfinite(x) and x >= -100 for x in values), "Invalid scores")
    return Counter(cases=len(values), ties=values.count(0), invalid=values.count(-100),
                   beats=sum(x > 0 for x in values), below=sum(-100 < x < 0 for x in values),
                   searches=1, all_tied=int(all(x == 0 for x in values)))


@lru_cache(maxsize=None)
def draw(tag):
    rec = read(D / (tag + ".json"))
    key = digest(rec["skill"])
    check(rec["tag"] == tag and tag.endswith("/" + key[:24]), "Wrong text in " + tag)
    ds, vs = rec["design"], rec["selection"]
    check(len(ds) == 84 and len(vs) == 36, "Panel size in " + tag)
    return key, -100 not in ds, -100 not in vs, parity(ds[2::3]), parity(vs[2::3])


def training(tags, skipped, cap, ineligible):
    stats, texts, design, selection = Counter(), Counter(), Counter(), Counter()
    for tag in tags:
        key, d, v, bp_d, bp_v = draw(tag)
        texts[key] += 1
        design.update(bp_d)
        selection.update(bp_v)
        stats["complete_design"] += d
        stats["complete_selection"] += v
        stats["complete_both"] += d and v
        stats["usable"] += d and v and tag not in ineligible
    missing = cap - len(tags) - sum(skipped.values())
    check(missing >= 0 and len(set(tags)) == len(tags), "Unexpected slot reuse")
    return dict(cap=cap, evaluated=len(tags), unexecuted=dict(skipped), pending=missing,
                distinct_texts=len(texts), repeat_draws=len(tags)-len(texts),
                ineligible_trace_checks=len(ineligible), bp_design=design, bp_selection=selection,
                **{k: stats[k] for k in ("complete_design","complete_selection","complete_both","usable")})


def opt_skips(folder, used, count):
    """A proposal that lost the gate still counts as an evaluation."""
    history = maybe(folder/"history.json")
    if history is not None:
        check(len(history) == count, "Wrong native length")
        for i, row in enumerate(history):
            if i in used:
                check(row["proposed_tag"] == used[i], "SkillOpt slot mismatch")
            elif row["reused"]:
                yield "reused"
            elif not row["proposed_tag"]:
                yield row["action"] if row["action"].startswith("skip") else "no-proposal"
            else:
                raise ValueError("Missing SkillOpt draw link")
        return
    # A live chain can have a completed fast step but no next slow callback yet.
    # A gap alone is insufficient evidence for a skip.
    for row in maybe(folder/"native/history.json", []):
        j = row["step"]
        slot = j + max(0, (j-1)//2 - 1)
        if slot not in used and row["action"].startswith("skip"):
            yield row["action"]


def evo_limit(key, folder, index):
    """Distinguish output truncation from exhaustion of the total character budget."""
    cfg = maybe(folder/"et-config.json")
    if not cfg:
        return "missing_receipt"
    response = maybe(D/"requests"/key/cfg["prefix"]/"ops"/f"evo{index:02d}-build.json")
    if not response:
        return "missing_receipt"
    out = response["completion"]["choices"][0]
    msg = response["request"]["messages"][-1]["content"]
    match = re.search(r"Maximum file size including metadata: (\d+) characters", msg)
    text = (out["message"].get("content") or "").strip()
    if text.startswith("```") and text.endswith("```") and "\n" in text:
        text = text.split("\n", 1)[1][:-3].strip()
    too_long = match and len(text.replace("\r\n","\n")) > int(match[1])
    cut = out.get("finish_reason") == "length"
    return ("oversize" if too_long else "other") + ("_truncated" if cut else "")


def chain(seed, init, arm, b, k, i):
    folder = Q/"runs"/str(seed)/init/arm
    name = f"d14-{init}-{arm}-{k}"
    n = b
    if arm != "set":
        name += f"-{b}"
        folder = folder/f"b{b}-k{k}"/str(i)
        n = b//k
    key = Path("ops")/name/str(seed)/str(i)
    used, skipped, limit, ineligible = {}, Counter(), Counter(), set()
    for file in (D/key/"usage").glob("*.json"):
        row = read(file)
        j = row["charged"]
        if arm == "set" and j >= b:
            continue  # shared prefix
        pos = j if arm == "set" else j//k
        check(0 <= pos < n and pos not in used and (arm == "set" or j % k == i)
              and row["target"].startswith(f"impl/train/{seed}/{j:03d}/"), "Wrong usage link")
        used[pos] = row["target"]
    details = {}
    if arm == "opt":
        skipped.update(opt_skips(folder, used, n))
    elif arm == "set":
        state = maybe(folder/"state.json", {})
        members = state.get("members", [])[:n//2]
        details["duplicate_members"] = {m["id"]:m["duplicate_of"] for m in members if m["duplicate_of"]}
        details["unique_by_round"] = [r["distinct_count"] for r in state.get("rounds", [])[:n//6]]
    else:
        for j, event in enumerate(maybe(folder/"events.json", {}).get("slots", [])):
            if "skipped" in event:
                check(j not in used, "Skip overlaps a scored opportunity")
                skipped[event["skipped"]] += 1
                if event["skipped"] == "invalid-or-oversize-file":
                    limit[evo_limit(key,folder,j)] += 1
            elif j in used:
                check(used[j] == event["cache_tag"], "Wrong adapter draw")
        if limit:
            details["invalid_file_breakdown"] = limit
        if arm == "trace":
            hist = maybe(folder/"trace-history.json", {})
            start = len(hist.get("records", []))
            for j, proposal in enumerate(hist.get("proposals", []), start):
                if j in used and proposal["patch"] is None:
                    ineligible.add(used[j])
    return list(used.values()), skipped, ineligible, details


def collapsed(draws, texts):
    """Compute per-problem best-of-text after pooling all replicates of identical text."""
    ordinary = metrics(draws)
    groups = defaultdict(list)
    for text, slot in zip(texts, draws):
        groups[text].extend(slot)
    means = [[fmean(v) for v in zip(*slots)] for slots in groups.values()]
    results = {}
    for i, family in enumerate(F):
        rows = [x[40*i:40*i+40] for x in means]
        score = fmean(max(v) for v in zip(*rows))
        fixed = max(map(fmean, rows))
        results[family] = dict(set=score, fixed=fixed, gain=score-fixed)
    pooled = {m:fmean(r[m] for r in results.values()) for m in ("set","fixed","gain")}
    old = {m:ordinary[m] for m in pooled}
    delta = {m:pooled[m]-old[m] for m in pooled}
    check(delta["set"] <= 1e-9 and delta["fixed"] <= 1e-9, "Pooling increased a maximum")
    return dict(text_slot_counts=[len(xs)//3 for xs in groups.values()], original=old,
                pooled=pooled, pooled_minus_original=delta, pooled_by_problem=results)


def cell(seed, name, spec, controls):
    init,b,k,arm = spec
    fn = f"{seed}-{name}.json"
    frozen = maybe(Q/"frozen"/fn)
    result = {"stage":"training" if not frozen else "frozen"}
    if b:
        tags, skips, blocked, chains = [], Counter(), set(), []
        for i in range(1 if arm=="set" else k):
            t, s, excluded, info = chain(seed,init,arm,b,k,i)
            chains.append(dict(slot=i, evaluated=len(t), unexecuted=s, **info))
            tags.extend(t)
            skips.update(s)
            blocked.update(excluded)
        if not frozen and not skips and len(tags) <= (36 if arm=="set" and b==72 else 0):
            return {"stage":"pending"}
        for tag in tags:
            if draw(tag)[0] == controls[init]["hash"]:
                controls[init]["tags"].add(tag)
        t = training(tags,skips,b,blocked)
        check(not frozen or not t["pending"], "Unaccounted opportunities in a frozen run")
        result.update(training=t,chains=chains)
    elif not frozen:
        return {"stage":"pending"}
    if frozen:
        check(len(frozen)==3, "Wrong frozen slot count")
        result["unique_exports"] = len(set(frozen))
        saved = maybe(Q/"scores"/fn)
        if saved:
            rows = saved["rows"]
            check(saved["hash"]==digest(frozen) and len(rows)==9, "Wrong readout")
            bp = Counter()
            for j,row in enumerate(rows):
                check(row["tag"]==f"impl/readout/{seed}/{j:03d}/"+digest(frozen[j//3])[:24],
                      "Mismatched readout rows")
                bp.update(parity(row["scores"][80:]))
            draws = [[v["scores"] for v in rows[i:i+3]] for i in (0,3,6)]
            result.update(stage="complete",bp_readout=bp,readout=collapsed(draws,frozen))
    return result


def audit():
    guard()
    manifest = read(Q/"manifest.json")
    controls = {i:dict(hash=digest(manifest["starting"][i]),tags=set()) for i in {v[0] for v in GROUPS.values()}}
    cells, errors = {}, {}
    for seed in manifest["seeds"]:
        for name,spec in GROUPS.items():
            label = f"{seed}-{name}"
            try:
                cells[label] = cell(seed,name,spec,controls)
            except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                errors[label] = str(exc)
    direct = {}
    for init, row in controls.items():
        tags = row["tags"]
        if tags:
            direct[init] = training(tags,Counter(),len(tags),set())
    return dict(stages=Counter(c["stage"] for c in cells.values()), errors=errors,
                starting_text_unique_draws=direct, cells=cells, notes=[
        "Partial logs. Pending includes future or unconfirmed opportunities. Only explicit skips and cache hits count as unexecuted.",
        "Evaluated counts draw links charged to that method, even shared draws, rejected edits and invalid programs. Never sum across overlapping budget cells.",
        "Complete_design and complete_selection require zero invalid results on the respective 84 and 36 retained-program scores. Usable requires both and excludes Trace fallback checks that cannot win. Failures still count in the primary score.",
        "Distinct_texts uses byte-identical documents. Repeat_draws includes deliberate independent repeats. Duplicate_members compares Skill-S candidates before the two prescribed draws.",
        "Starting_text_unique_draws deduplicates draw IDs across methods, budgets and chains for that exact text. It includes identical re-proposals.",
        "BP ties are exact matches to Best Fit. All_tied counts whole retained searches with every BP instance at zero.",
        "Pooling groups identical text slots before per-instance and per-family maxima, averaging all their draws including failures. A repeated single text has pooled gain zero. Pooled minus original is a sensitivity, not a replacement metric.",
        "Evo invalid_file_breakdown is a subset of invalid-or-oversize-file. A length stop can coincide with exceeding the character limit."
    ])


def tests():
    def constant(x):
        return [x]*120
    alt = [1,-1]*60
    draws = [[alt]*3,[[-x for x in alt]]*3,[constant(0)]*3]
    r = collapsed(draws,["A","A","A"])
    check(r["original"]["gain"]==1 and r["pooled"]["gain"]==0, "Single-text control")
    check(collapsed(draws,["A","B","C"])["pooled_minus_original"]["set"]==0,"Distinct-text control")
    draws = [[constant(v)]*3 for v in (9,1,2)]
    z = collapsed(draws,["A","B","A"])
    check(z["pooled"]["set"]==5.5 and z["pooled_minus_original"]["fixed"]==-3.5, "Pooling")
    check(parity([0,-100,-2,1])["ties"]==1 and parity([0]*28)["all_tied"]==1, "Reference parity")


def archived_tests():
    folder = D.parent/"lace-rounds-v1"
    if not (folder/"scores.json").is_file():
        return
    rows = read(folder/"scores.json")["rows"]
    saved = read(folder/"results.json")["by_seed"]
    checked = 0
    for seed, entry in read(folder/"frozen.json")["teams"].items():
        for method, tags in entry["tags"].items():
            draws = [[rows[k]["scores"] for k in slot] for slot in tags]
            texts = entry["texts"][method]
            result = collapsed(draws,texts)
            for k, original in (("set","U"), ("fixed","fixed"), ("gain","within")):
                expected = saved[seed][method][original]
                check(abs(result["original"][k]-expected)<1e-9, "Archive discrepancy")
                if len(set(texts))==3:
                    check(abs(result["pooled"][k]-expected)<1e-9,"Distinct texts changed")
            same = collapsed(draws,["x"]*3)["pooled"]
            check(abs(same["gain"])<1e-9, "Single-text gain")
            check(abs(same["set"]-fmean(x for slot in draws for d in slot for x in d))<1e-9,
                  "Single-text mean")
            checked += 1
    print("Archived readouts checked",checked)


if __name__=="__main__":
    if sys.argv[1:] not in ([],["--check"]):
        raise SystemExit(__doc__)
    tests()
    if sys.argv[1:]:
        archived_tests()
    data = audit()
    if not sys.argv[1:]:
        guard()
        (D/"fragility.json").write_text(json.dumps(data,allow_nan=False,indent=2,sort_keys=True)+"\n")
    print(dict(data["stages"]),data["errors"])
    if data["errors"]:
        raise SystemExit(1)
