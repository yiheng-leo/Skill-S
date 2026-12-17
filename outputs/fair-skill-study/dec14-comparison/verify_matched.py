"""Read-only matched-panel audit. Standard library only. No model or evaluator calls.

python3 -B verify_matched.py                    # progress or completed run
python3 -B verify_matched.py --require-complete # full 6-seed gate

Checks saved requests, raw cost transformations and choices. Cannot establish
provider determinism, reconstruct absent receipts, or independently validate
the routes. Blind choices for old methods are retrospective by construction.
"""
from collections import Counter
from functools import lru_cache
from itertools import permutations
from pathlib import Path
from statistics import fmean, mean
import argparse
import os
import ast
import hashlib
import json
import math
import random
import sys

HERE = Path(os.environ.get("SKILL_S_RESULTS", Path(__file__).resolve().parent))
ROOT = HERE.parent
OLD = ROOT / "lace-rounds-v1"
FAM = ("tsp", "cvrp", "bp")
SEEDS = (701, 702, 703, 801, 802, 803)
ARMS = ("joint", "native", "evo", "trace")
NS = "dec14-comparison"
TEST = "lace-rounds-v1-test"
MODEL = "CS/DeepSeek-V4-Flash-FP8"
RETRY = "\nPlease follow the requested JSON array format exactly, e.g. [0,1,0,2,0,1,0,1,1,2]."
MANDATE = "\nUse the fixed skill below to write a feasible constructive heuristic. Return only compact Python code. No third-party packages or external state.\nFixed skill:\n"
SECOND = "\nUse this feedback to make a substantive improvement consistent with the fixed skill."
FORMS = list(permutations(range(3)))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def digest(x, compact=True):
    s = json.dumps(x, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":") if compact else None)
    return hashlib.sha256(s.encode()).hexdigest()


def seed(x):
    return int(digest(x, False)[:7], 16)


def close(x, y):
    return abs(x-y) < 1e-8


def strip_fence(raw):
    rows = (raw or "").strip().splitlines()
    if len(rows) >= 2 and rows[0].startswith("```") and rows[-1].strip() == "```":
        rows = rows[1:-1]
    return "\n".join(rows).strip()


def text_constant(filename, name):
    tree = ast.parse((HERE / filename).read_text(encoding="utf-8"))
    node, = [a.value for a in tree.body if isinstance(a, ast.Assign)
             and isinstance(a.targets[0], ast.Name) and a.targets[0].id == name]
    return ast.literal_eval(node)


def receipt(tag, system, prompt, value, temp, limit):
    raw = read(ROOT / "calls" / (tag+".json"))
    q = dict(model=MODEL, seed=value, user="fair-study-"+str(value),
             temperature=temp, max_tokens=limit,
             messages=[dict(role="system", content=system), dict(role="user", content=prompt)])
    check(raw["request"] == q and raw["signature"] == digest(q, False),
          "Request mismatch "+tag)
    return strip_fence(raw["completion"]["choices"][0]["message"].get("content"))


def reference(c):
    # Independently reconstruct the simple deterministic reference costs.
    if c["family"] == "bp":
        bins = []
        for x in c["items"]:
            k = min((j for j, v in enumerate(bins) if v >= x),
                    key=bins.__getitem__, default=len(bins))
            if k == len(bins):
                bins.append(c["capacity"])
            bins[k] -= x
        return len(bins)
    xy = c["coordinates"]
    cap = room = c.get("capacity", 1)
    demand = c.get("demands", [0] * len(xy))
    left = set(range(1, len(xy)))
    cur, cost = 0, 0.
    while left:
        nxt = min((k for k in left if demand[k] <= room),
                  key=lambda k: (math.dist(xy[cur], xy[k]), k), default=0)
        check(nxt or cur, "Infeasible reference: "+c["id"])
        cost += math.dist(xy[cur], xy[nxt])
        if nxt:
            room -= demand[nxt]
            left.remove(nxt)
        else:
            room = cap
        cur = nxt
    return cost + math.dist(xy[cur], xy[0])


def observable(c):
    if c["family"] == "bp":
        return {"bin_capacity": c["capacity"], "first_arriving_item": c["items"][0]}
    z = {"xy": [[round(v, 5) for v in pt] for pt in c["coordinates"]], "depot": 0}
    if c["family"] == "cvrp":
        z.update(capacity=c["capacity"], demands=c["demands"])
    return z


def verify(require_complete=False):
    manifest = read(HERE/"manifest.json")
    check(manifest["seeds"] == list(SEEDS) and manifest["model"] == MODEL, "Plan")
    for folder, field in [(ROOT,"shared"), (HERE,"files")]:
        for name, val in manifest[field].items():
            check(sha(folder/name) == val, "Changed since locking: "+name)
    lock = read(OLD/"training-lock.json")
    for name in ("fair_shared.py","instances.json"):
        check(sha(ROOT/name) == lock["source"][name], "Old inputs changed: "+name)
    train = read(OLD/"training-inputs.json")
    check(train == read(ROOT/"instances.json"), "Training input mismatch")
    cases = read(OLD/"instances.json")["cases"]
    check(len(cases) == 120 and all(c["family"] == FAM[i//40] for i,c in enumerate(cases)),
          "Wrong test panel order")
    check(all(len(train[k]) == n and all(c["family"] == FAM[i%3] for i,c in enumerate(train[k]))
              for k,n in (("design",84),("selection",36))), "Wrong training panel order")
    items = cases + train["design"] + train["selection"]
    check(len({digest([c["family"], c.get("coordinates"), c.get("demands"),
                       c.get("items"), c.get("capacity")]) for c in items}) == 240,
          "Duplicated observed instance across splits")
    references = {c["id"]: reference(c) for c in items}
    frozen = read(OLD/"frozen.json")
    scores = read(OLD/"scores.json")
    check(sha(OLD/"frozen.json") == scores["frozen"] and
          [c["id"] for c in cases] == scores["ids"], "Legacy readout mismatch")
    # Pin task and contract to the earlier prompts, without importing any project code.
    task = {}
    system = text_constant("blind.py", "SYSTEM")
    for f in FAM:
        file = ROOT/"calls"/"fair-confirm-common/701/initial/0/inner"/f/"1.json"
        task[f] = read(file)["request"]["messages"][1]["content"].split(MANDATE)[0]
    counts = {a: Counter() for a in ARMS}
    skips = {a: Counter() for a in ARMS[2:]}
    finished = []
    program_files = {a: set() for a in ARMS}
    failed_pairs, changed_pairs = [], []
    first_choice = Counter()
    anchors = frozen["teams"]["701"]["texts"]["initial"]

    @lru_cache(None)
    def training_costs(source, split, idx):
        panel = train[split][idx::3]
        key = digest([source,split,FAM[idx],panel],False)
        saved = read(ROOT/"scores"/(key+".json"))
        check(len(saved["raw"]) == len(saved["scores"]) == len(panel), "Train shape "+key)
        for obj, case, val in zip(saved["raw"],panel,saved["scores"]):
            expected = (100*(references[case["id"]]/obj["cost"]-1)
                        if "cost" in obj else -100.)
            check(close(val, expected), "Training reference score "+key)
        return saved["scores"]

    @lru_cache(None)
    def record(tag):
        r = read(ROOT/"records"/(tag+".json"))
        check(r["mode"] == "sequential" and r["tag"] == tag and
              r["signature"] == digest([tag,r["skill"],"sequential"],False), "Record "+tag)
        check(len(r["design"]) == 84 and len(r["selection"]) == 36 and
              all(math.isfinite(x) for x in r["design"] + r["selection"]), "Scores "+tag)
        parts = tag.split("/")
        for idx,f in enumerate(FAM):
            trials = r["trials"][f]
            check(len(trials) == 2, "Draft count "+tag)
            for n,t in enumerate(trials,1):
                check(t["iteration"] == n and len(t["design"]) == 28, "Draft shape "+tag)
                base = task[f] + MANDATE + r["skill"]
                qtag = tag + f"/inner/{f}/{n}"
                if n == 2:
                    p = trials[0]
                    fb = "Design scores vs reference (higher is better): "+str([round(v,1) for v in p["design"]])+"."
                    if p["error"]:
                        fb += " Evaluator returned: " + p["error"]
                    base += "\nPrior program:\n" + p["source"] + "\n" + fb + SECOND
                if parts[0] == TEST:
                    nonce = seed([TEST,*parts[1:4],f,str(n)])
                elif parts[0] == NS:
                    nonce = seed([NS,*parts[3:],"inner",f,str(n)])
                else:
                    nonce = seed(qtag)
                answer = receipt(qtag, "Write a deterministic compact Python heuristic.",base,nonce,.7,2200)
                check(answer == t["source"], "Source differs from receipt "+qtag)
                check(t["design"] == training_costs(answer,"design",idx), "Design mismatch "+qtag)
            best = max(trials,key=lambda t: (-t["design"].count(-100),mean(t["design"])))
            check(r["selected"][f] == best["iteration"] and r["design"][idx::3] == best["design"]
                  and r["sources"][f] == (best["source"] if max(best["design"]) > -100 else ""),
                  "Retention "+tag)
            check(r["selection"][idx::3] == training_costs(r["sources"][f],"selection",idx),
                  "Selection mismatch "+tag)
        return r

    def training(a,s,j,start):
        d = HERE/"train"/a/str(s)/str(j)
        if not (d/"events.json").exists():
            return False
        event = read(d/"events.json")
        done = (d/"final.json").exists()
        log = event["slots"]
        check(0 < len(log) <= 12 and log[0]["tag"] == start["tag"], f"Init {a}/{s}/{j}")
        counts[a]["starts"] += 1
        counts[a]["slots"] += len(log)
        seen = {}
        for i,entry in enumerate(log):
            if "skipped" in entry:
                check(a == "evo" and i > 0, "Unexpected skipped rollout")
                skips[a][entry["skipped"]] += 1
                continue
            key = start["tag"] if i == 0 else f"{NS}/train/{a}/{s}/{j}/eval{i:02d}"
            actual = record(key)
            check(entry == dict(tag=key,sha=digest(actual["skill"]),
                                selection=fmean(actual["selection"]),design=fmean(actual["design"])),
                  "Slot score mismatch "+key)
            if a == "trace" and i < 9:
                check(actual["skill"] == start["skill"], "Trace collection used an edited skill")
            seen[key] = actual
            counts[a]["evaluated"] += 1
        if done:
            final = read(d/"final.json")
            check(len(log) == 12 and log == final["log"] and final["starter"] == digest(start["skill"])
                  and final["revision"] == manifest["upstream"][a] and
                  final["text"] in [z["skill"] for z in seen.values()], f"Chain {a}/{s}/{j}")
            if a == "evo":
                high = max(fmean(z["selection"]) for z in seen.values())
                check(any(z["skill"] == final["text"] and close(fmean(z["selection"]),high)
                          for z in seen.values()), "Export not frontier best")
            else:
                state = read(d/"trace-history.json")
                check(len(state["proposals"]) == 3 and len(state["traces"]) == 27, "Trace counts")
                winner = start["skill"]
                high = fmean(q["selection"] for q in log[:9])
                for candidate, slot in zip(state["proposals"],log[9:]):
                    check(candidate["tag"] == slot["tag"] and
                          seen[slot["tag"]]["skill"] == candidate["skill"], "Trace candidate")
                    if candidate["patch"] and slot["selection"] > high:
                        winner,high = candidate["skill"],slot["selection"]
                check(final["text"] == winner, "Trace selection")
            counts[a]["chains"] += 1
        return done

    def choices(a,s,bank):
        folder = HERE/"choices"/a
        guesses = [None]*120
        retries = []
        for b in range(12):
            p = folder/str(s)/f"b{b}.json"
            if not p.exists():
                continue
            batch = read(p)
            g = b//4
            ids = list(range(g*40,g*40+40))
            random.Random(seed(["route-v1",s,g])).shuffle(ids)
            ix = ids[b%4*10:(b%4+1)*10]
            perm = list(FORMS[(b+SEEDS.index(s))%6])
            obj = dict(task=task[FAM[g]].rsplit("\n",1)[0],
                       choices=[bank[j] for j in perm], instances=[observable(cases[k]) for k in ix])
            base = json.dumps(obj,ensure_ascii=False,separators=(",",":"))
            check(batch["signature"] == digest([system,base]) and
                  batch["indices"] == ix and batch["order"] == perm, f"Blind input {a}/{s}/{b}")
            for attempt in range(2):
                tag = f"{NS}/blind/{a}/{s}/{b}/{attempt}"
                out = receipt(tag,system,base + (RETRY if attempt else ""),
                              seed(["blind",s,b,attempt]),0.,250)
                try:
                    vec = json.loads(out)
                except ValueError:
                    continue
                if isinstance(vec,list) and len(vec) == 10 and all(type(v) is int and v in range(3) for v in vec):
                    break
            else:
                attempt,vec = 2,[0]*10
            predicted = [perm[v] for v in vec]
            check(batch["retry"] == attempt and batch["predicted"] == predicted, "Blind decision "+tag)
            for i,v in zip(ix,predicted):
                guesses[i] = v
            retries.append(attempt)
            counts[a]["blind_batches"] += 1
            counts[a]["format_retries"] += int(attempt > 0)
            counts[a]["fallback_batches"] += int(attempt == 2)
            first_choice[a] += vec.count(0)
        commit = folder/f"{s}.json"
        if not commit.exists():
            return False
        check(None not in guesses and read(commit) == dict(picks=guesses, texts=digest(bank),
              retries=retries,instances=sha(OLD/"instances.json")), f"Uncommitted choices {a}/{s}")
        counts[a]["blind_panels"] += 1
        return True

    def test(a,s,j,d,text):
        tag = f"{TEST}/{s}/{j}/{d+1}/{digest(text)[:24]}"
        if a in ARMS[:2]:
            check(frozen["teams"][str(s)]["tags"][a][j][d] == tag, "Frozen job "+tag)
            row = scores["rows"][tag]
            folder = OLD
        else:
            p = HERE/"readout"/a/str(s)/f"{j}-{d}.json"
            if not p.exists():
                return False
            folder = HERE
            row = read(p)
            check(row["tag"] == tag and row["skill"] == digest(text), "Test "+tag)
            counts[a]["historical_draws"] += int(tag in scores["rows"])
        r = record(tag)
        check(r["skill"] == text and len(row["scores"]) == 120, "Unmatched skill "+tag)
        errors = []
        for g,f in enumerate(FAM):
            src = r["sources"][f]
            if folder == OLD:
                check(digest(src) == row["code"][f], "Source hash "+tag)
            inputs = cases[g*40:(g+1)*40]
            key = digest([src,inputs,"batch8","score-v1"])+".json"
            program_files[a].add(key)
            results = read(folder/"program-scores"/key)["rows"]
            check(len(results) == 40, "Expected 40 in "+key)
            for idx,(x,c) in enumerate(zip(results,inputs)):
                check(x["case"] == c["id"], "Case mismatch "+key)
                if "error" in x:
                    val = -100.
                    errors.append(dict(case=x["case"],error=x["error"]))
                else:
                    val = 100*(references[c["id"]]/x["cost"] - 1)
                check(close(x["score"],val) and close(row["scores"][40*g+idx],val), "Score mismatch "+key)
        check(errors == row["errors"], "Failure list "+tag)
        counts[a]["draws"] += 1
        counts[a]["invalid_cases"] += len(errors)
        return True

    for s in SEEDS:
        ss = str(s)
        bank = frozen["teams"][ss]["texts"]
        check(bank["initial"] == anchors, "Starts changed between seeds")
        legacy = read(OLD/"history"/ss/"joint"/"g5.json")
        complete = True
        for j,txt in enumerate(anchors):
            start = record(f"fair-confirm-common/{s}/initial/{j}")
            chain = ROOT/"confirm-study"/f"seed-{s}"/f"chain-{j}"
            hist = read(chain/"history.json")
            check(len(hist) == 12 and start["skill"] == hist[0]["skill"] == txt and
                  hist[0]["selection"] == start["selection"] and (chain/"initial.md").read_text() == txt
                  and read(chain/"final.json")["skill"] == bank["native"][j], "Legacy native start")
            m = legacy["members"][j]
            check(m["tags"][0] == start["tag"] and m["skill"] == txt, "Legacy joint start")
            other = read(ROOT/"records"/(m["tags"][1]+".json"))
            check(other["skill"] == txt, "Legacy joint second draw")
            for field,k in [("design","design_both"),("selection","selection")]:
                check(m[k] == [(x+y)/2 for x,y in zip(start[field],other[field])], "Legacy average")
            for a in ARMS[:2]:
                counts[a]["starts"] += 1
            for a in ARMS[2:]:
                complete = training(a,s,j,start) and complete
        for a in ARMS:
            if a in ARMS[:2]:
                texts = bank[a]
            else:
                trained = HERE/"trained"/a/(ss+".json")
                if not trained.exists():
                    complete = False
                    continue
                texts = read(trained)["texts"]
                check(texts == [read(HERE/"train"/a/ss/str(j)/"final.json")["text"]
                                for j in range(3)], "Exported bank "+a+"/"+ss)
            committed = choices(a,s,texts)
            if a in ARMS[:2]:
                check(committed,"Missing pre-existing choice receipts")
            elif not committed:
                check(not any((HERE/"readout"/a/ss).glob("*.json")), "Scores without choices")
                complete = False
                continue
            for j,txt in enumerate(texts):
                for d in range(3):
                    complete = test(a,s,j,d,txt) and complete
        if complete:
            finished.append(s)

    historical = {p.name for p in (OLD/"program-scores").glob("*.json")}
    compared = program_files["evo"] | program_files["trace"]
    overlap = historical & compared
    for key in sorted(overlap):
        old,new = [read(d/"program-scores"/key)["rows"] for d in (OLD,HERE)]
        for x,y in zip(old,new):
            if not close(x["score"],y["score"]):
                item = dict(panel=key,case=x["case"],old=x["score"],new=y["score"])
                changed_pairs.append(item)
                if ("error" in x) != ("error" in y):
                    failed_pairs.append(item)
    for a in ARMS:
        counts[a]["distinct_program_panels"] = len(program_files[a])
        counts[a]["first_position_picks"] = first_choice[a]
    completed = (HERE/"complete.json").is_file()
    if completed:
        check(finished == list(SEEDS) and read(HERE/"complete.json") ==
              {"seeds": list(SEEDS),"manifest": sha(HERE/"manifest.json")}, "Invalid completion marker")
    result = dict(status="complete" if completed else "partial", seeds_complete=finished,
                  counts=counts, skipped_slots=skips, matched_program_panels=len(overlap),
                  different_scores=len(changed_pairs), different_penalties=len(failed_pairs),
                  examples=changed_pairs[:8], inner_receipt_checks=record.cache_info().misses*6,
                  distinct_training_panels=training_costs.cache_info().misses)
    if require_complete:
        check(completed, "All six seeds and complete.json required")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    try:
        summary = verify(args.require_complete)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as e:
        print(json.dumps({"status":"error","reason":str(e)[:250]}))
        sys.exit(1)
    print(json.dumps(summary, indent=2))
    if summary["different_scores"]:
        sys.exit(2)
