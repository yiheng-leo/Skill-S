"""Offline audit of native SkillOpt and adapted EvoSkill on unchanged design/selection rows.

Reads scores, request metadata, text and proposal histories only. No evaluator,
provider or candidate code imported or run. Does not read any test-case scores.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import shutil
from statistics import fmean, median

D = Path(__file__).resolve().parent
P = D.parent
EVO = P / "dec14-comparison"
OLD = P / "lace-rounds-v1"
F = ("tsp", "cvrp", "bp")
SEEDS = ("701", "702", "703", "801", "802", "803")
EPS = 1e-9


def read(p):
    return json.loads(p.read_text())


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def guard():
    if (D / "STOP").exists() or shutil.disk_usage(D).free < 40.25 * 2**30:
        raise SystemExit("Paused at STOP or storage guard")


def sign(x):
    return "win" if x > EPS else "loss" if x < -EPS else "tie"


def counts(xs):
    n = Counter(map(sign, xs))
    return [n[k] for k in ("win", "tie", "loss")]


def mean(rec):
    return fmean(rec["selection"])


@lru_cache(maxsize=24)
def record(tag):
    """Verify the two panels via per-family cache hashes of code and actual inputs."""
    rec = read(P / "records" / (tag + ".json"))
    assert rec["tag"] == tag and rec["mode"] == "sequential"
    assert rec["signature"] == digest([tag, rec["skill"], "sequential"])
    for i, f in enumerate(F):
        assert len(rec["trials"][f]) == 2
        for split in ("design", "selection"):
            # On total failure the design score is from the failed draft, while
            # the selection evaluator receives the empty fallback source.
            source = rec["sources"][f]
            if split == "design":
                source = rec["trials"][f][rec["selected"][f] - 1]["source"]
            key = digest([source, split, f, PANEL[split][i::3]])
            assert read(P / "scores" / (key + ".json"))["scores"] == rec[split][i::3]
    return rec


def native(seed, slot):
    path = P / "confirm-study" / ("seed-" + seed) / f"chain-{slot}"
    history = read(path / "history.json")
    assert len(history) == 12
    start = record(f"fair-confirm-common/{seed}/initial/{slot}")
    assert history[0]["skill"] == start["skill"]
    current = start
    for row in history[1:]:
        tag = row["proposed_tag"].replace("fair-skillopt/", "fair-confirm-native/").replace(
            "fair-common/", "fair-confirm-common/")
        child = record(tag)
        accepted = row["action"].startswith("accept")
        assert accepted == (mean(child) > mean(current) + EPS)
        if accepted:
            current = child
        assert row["selection"] == current["selection"]
        yield child, current, accepted
    export = read(path / "final.json")
    assert export["cache_tag"] == current["tag"] and export["skill"] == current["skill"]


def evo(seed, slot):
    path = EVO / "train" / "evo" / seed / str(slot)
    chain = read(path / "final.json")
    assert len(chain["log"]) == 12
    docs = {"base": record(chain["log"][0]["tag"])}
    for j, row in enumerate(chain["log"][1:], 1):
        event = read(path / f"evo{j:02d}.json")
        child = None
        if "tag" in row:
            child = record(row["tag"])
            assert digest(child["skill"]) == row["sha"]
        elif row["skipped"] == "identical-program":
            child = docs[event["reused"]]
        else:
            assert row["skipped"] == event["skipped"] == "invalid-or-oversize-file"
        admitted = False
        if child:
            assert abs(mean(child) - event["score"]) < EPS
            docs[event["child"]] = child
            admitted = event["child"] in [item[0] for item in event["frontier"]]
        leader, score = event["frontier"][0]
        assert abs(mean(docs[leader]) - score) < EPS
        yield child, docs[leader], admitted
    assert docs[leader]["skill"] == chain["text"]


def redraw(seed, slot, text, n):
    tag = f"lace-rounds-v1-test/{seed}/{slot}/{n}/{digest(text)[:24]}"
    doc = record(tag)
    assert doc["skill"] == text
    # Same requested seed and model for starter and export at each draft.
    for f in F:
        for i in ("1", "2"):
            req = read(P / "calls" / tag / "inner" / f / (i + ".json"))["request"]
            key = ["lace-rounds-v1-test", seed, str(slot), str(n), f, i]
            assert req["seed"] == int(digest(key)[:7], 16)
            assert req["model"] == "CS/DeepSeek-V4-Flash-FP8" and req["temperature"] == .7
            assert "Fixed skill:\n" + text in req["messages"][-1]["content"]
    return doc


def audit(method, seed, slot):
    start = leader = record(f"fair-confirm-common/{seed}/initial/{slot}")
    seen = {start["tag"]}
    c = Counter()
    trajectory = [mean(start)]
    reasons = []
    for child, new, admitted in method(seed, slot):
        c["admitted"] += admitted
        if child is None:
            reason = "invalid_text"
        elif child["tag"] in seen:
            reason = "reused"
        elif child["selection"] == leader["selection"]:
            reason = "same_vector"
            c["same_design_too"] += child["design"] == leader["design"]
            c["identical_code"] += child["sources"] == leader["sources"]
        else:
            reason = sign(mean(child) - mean(leader))
        if child:
            seen.add(child["tag"])
            assert abs(mean(new) - max(mean(leader), mean(child))) < EPS
        c[reason] += 1
        reasons.append(reason)
        leader = new
        trajectory.append(mean(new))
    assert len(reasons) == 11
    name = f"{seed}-{'ABC'[slot]}"
    past = mean(leader) - mean(start)
    fresh = []
    for n in (1, 2, 3):
        before, after = [redraw(seed, slot, z["skill"], n) for z in (start, leader)]
        assert before["tag"] != start["tag"] and after["tag"] != leader["tag"]
        fresh.append(dict(starter=mean(before), final=mean(after), difference=mean(after)-mean(before),
                          starter_invalid=before["selection"].count(-100),
                          final_invalid=after["selection"].count(-100),
                          family_change=[fmean(after["selection"][i::3])-fmean(before["selection"][i::3])
                                         for i in range(3)]))
    return dict(name=name, changed=leader["skill"] != start["skill"], counts=dict(c),
                gate=trajectory, event=reasons, gate_delta=past, fresh=fresh,
                recheck_delta=fmean(q["difference"] for q in fresh))


def summarize(rows):
    c = sum((Counter(r["counts"]) for r in rows), Counter())
    positive = [r for r in rows if r["gate_delta"] > EPS]
    valid = [r for r in positive if not any(q["starter_invalid"] or q["final_invalid"] for q in r["fresh"])]
    def stats(rr):
        v = [r["recheck_delta"] for r in rr]
        return dict(chains=len(rr),gate_mean=fmean(r["gate_delta"] for r in rr),
                    replay_mean=fmean(v), replay_median=median(v), replay_WTL=counts(v),
                    all_three_wins=sum(all(q["difference"] > EPS for q in r["fresh"]) for r in rr),
                    draws_WTL=counts([q["difference"] for r in rr for q in r["fresh"]]))
    return dict(counts=dict(c), all_chains=stats(rows), strict_gain=stats(positive),
                strict_gain_valid=stats(valid), text_changed=sum(r["changed"] for r in rows),
                curve=[fmean(col) for col in zip(*(r["gate"] for r in rows))],
                by_seed={s:stats([r for r in rows if r["name"].startswith(s)]) for s in SEEDS},
                rows=rows)


def main():
    global PANEL
    guard()
    PANEL=read(P/"instances.json")
    assert __debug__ and PANEL == read(OLD/"training-inputs.json")
    assert len(PANEL["design"]) == 84 and len(PANEL["selection"]) == 36
    out={"panel_sha256":digest(PANEL), "families":F, "seeds":SEEDS}
    for name, method in (("SkillOpt",native), ("EvoSkill",evo)):
        rows=[]
        for s in SEEDS:
            guard()
            rows.extend(audit(method,s,j) for j in range(3))
        out[name]=summarize(rows)
        print(name,{k:v for k,v in out[name].items() if k not in ("rows","by_seed")})
    guard()
    return out


def report(out):
    methods = ("SkillOpt", "EvoSkill")
    lines = [
        "# Does an improvement survive a fresh implementation?",
        "",
        "We held the problems fixed and changed the code the agent wrote. Of the chains whose final skill beat its starter during training, "
        "**6 of 11 SkillOpt chains and 3 of 9 EvoSkill chains** still beat the starter on average when both texts were implemented again. "
        "This is a reason to verify an apparent gain before trusting it.",
        "",
        "This is a retrospective check on six training seeds. The three chains per seed started from A, B and C. The methods used the same starters. Each reported score is a mean over 36 selection cases, 12 each for TSP, CVRP and online bin packing. The same 84 design cases guided both original and later two-draft searches. I verified the score files against hashes of the program and exact input cases. No test scores were read, no code was regenerated and no model calls were made.",
        "",
        "## Why did training scores stay flat?",
        "",
        "Each method had 18 chains with 11 opportunities to update after the starter. For each opportunity, compare the proposed skill to the leading skill **before** that step. These categories are mutually exclusive.",
        "",
        "| Method | Used a cached result | Invalid proposal | Fresh, same 36 scores | Fresh, tied mean only | Fresh, worse | Fresh, better | Total |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in methods:
        c = Counter(out[name]["counts"])
        values = [c[k] for k in ("reused","invalid_text","same_vector","tie","loss","win")]
        assert sum(values) == 198
        lines.append("| " + name + " | " + " | ".join(map(str, values + [sum(values)])) + " |")
    lines.extend([
        "",
        "For 76 of the 77 SkillOpt matches and all 55 EvoSkill matches, the 84 design scores matched too. None of the matches had identical retained Python source across all three problems. Different code can produce the same scores. Neither unchanged scores nor a late plateau proves that another update would be useless.",
        "",
        "SkillOpt accepted 15 edits. EvoSkill admitted 63 proposals to its pool of three possible parents. Only 12 increased the best score. An admission can help future exploration without changing the current best.",
        "",
        "## Was the improvement repeatable?",
        "",
        "Freeze the final skill and starter from each chain. Each had three archived searches with the same requested model seeds for each pair. Each search wrote two drafts per problem, chose a draft on the design cases, and scored that draft on the selection cases. Compare final minus starter within each pair, then average the three differences. Positive means the final skill won. Ties use a tolerance of one billionth of a point.",
        "",
        "| Chains that improved during training | Count | Fresh wins / ties / losses | Won all three pairs | Mean training gain | Mean fresh gain | Median fresh gain |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for group, note in (("strict_gain",""),("strict_gain_valid"," (no failed pair)")):
        for name in methods:
            t=out[name][group]
            wtl=" / ".join(map(str,t["replay_WTL"]))
            lines.append(f'| {name}{note} | {t["chains"]} | {wtl} | {t["all_three_wins"]} | {t["gate_mean"]:+.3f} | {t["replay_mean"]:+.3f} | {t["replay_median"]:+.3f} |')
    lines.extend([
        "",
        "The first two rows include all failures. An invalid program scores −100 per affected case. SkillOpt 703-A had one failed CVRP implementation. EvoSkill 802-B had two failed bin packing implementations. Each failed on all 12 cases of that problem. These failures strongly affect the mean. The last two rows are a sensitivity check excluding those entire chains. Never silently remove them.",
        "",
        "A concrete example with no invalid programs is SkillOpt 702-B. Two edits passed the gate. The final text beat its starter by 1.657 points during training. Here is the same comparison with three fresh implementations.",
        "",
        "| Search | Starter B | Final skill | Difference |",
        "|---|---:|---:|---:|"
    ])
    example=next(r for r in out["SkillOpt"]["rows"] if r["name"]=="702-B")
    assert not any(t["starter_invalid"] or t["final_invalid"] for t in example["fresh"])
    a,b=example["gate"][0],example["gate"][-1]
    lines.append(f"| Original | {a:.3f} | {b:.3f} | {b-a:+.3f} |")
    for j,x in enumerate(example["fresh"],1):
        lines.append(f'| Fresh {j} | {x["starter"]:.3f} | {x["final"]:.3f} | {x["difference"]:+.3f} |')
    a,b=[fmean(r[k] for r in example["fresh"]) for k in ("starter","final")]
    lines.extend([
        f"| Fresh mean | {a:.3f} | {b:.3f} | {b-a:+.3f} |",
        "",
        "## What to change in the next pilot",
        "",
        "Keep each method’s normal acceptance rule and freeze all final skill texts first. Set aside an equal verification budget for every method. Reimplement the starters and finalists with matched fresh seeds on the same cases. Log differences and invalid programs. Keep these results separate from the search so they cannot affect acceptance. For a direct estimate of per-edit reliability, preselect which proposed edits and their previous leaders will receive the same independent check, including rejected proposals.",
        "",
        "These records only verify endpoints. Multiple updates can separate a starter and its finalist. We cannot label individual decisions as mistakes or estimate their false acceptance rate. Conditioning on a positive training gain can inflate the original difference. Failures, imperfect seed control and three noisy repeats also matter. Each method uses shared cases and six seed blocks. The 18 chains are correlated, and this analysis cannot rank the methods or establish convergence.",
        "",
        "Run `python3 -B gate_audit.py` in this directory to reproduce the check. The JSON includes all chains, including ties and unchanged texts, per-step scores, per-problem changes and all three paired redraws.",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    result=main()
    text=report(result)
    guard()
    (D/"gate_audit.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n")
    (D/"gate_audit.md").write_text(text)
