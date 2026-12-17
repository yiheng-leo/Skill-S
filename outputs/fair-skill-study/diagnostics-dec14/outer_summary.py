"""Offline reader for outer.py. Run normally to replace two compact summaries,
or with --check to compare scoring and pairing against archived and synthetic data.
No trainer, evaluator, user code or external packages are imported.
"""
import csv
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import shutil
from statistics import fmean as avg, stdev
import sys
import tempfile

D = Path(__file__).resolve().parent
Q = D / "outer"
SEEDS = (91501, 91502, 91503)
F = ("tsp", "cvrp", "bp")
ARMS = ("set", "opt", "evo", "trace")
CASES = (("simple", 36, 3, ARMS), ("simple", 36, 1, ARMS[1:]),
         ("simple", 72, 3, ARMS), ("minimal", 36, 3, ARMS[:2]),
         ("A-strict", 36, 3, ARMS[:2]))
GROUPS = {f"{t}-{b}-{k}-{a}": (t,b,k,a) for t,b,k,arms in CASES for a in arms}
GROUPS.update({t+"-unchanged":(t,0,1,"unchanged") for t in ("simple","minimal","A-strict")})
EPS = 1e-9
MAIN = ("set","fixed","gain","held_set","held_fixed","held_gain","single_draw",
        "failures","failed_programs","train_choice")
STABILITY = ("selection_train","selection_fresh","selection_gap","slot_abs_shift","slot_sd")
ALL = MAIN + STABILITY


def check(condition, message):
    if not condition:
        raise ValueError(message)


def guard():
    if shutil.disk_usage(D).free < 40.25 * 2**30:
        raise SystemExit("Storage guard, no summaries written.")


def read(path):
    return json.loads(path.read_text())


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def choose(scores, values):
    best = max(scores)
    return avg(v for s,v in zip(scores,values) if s >= best - EPS)


def scores(draws, index, train=None):
    """Input dimensions are 3 slots, 3 draws per slot, 120 readout rows."""
    matrix = [[avg(x[i] for x in slot) for i in index] for slot in draws]
    means = list(map(avg, matrix))
    full = avg(max(v) for v in zip(*matrix))
    fixed = max(means)
    held, const = [], []
    for r in range(3):
        two = [[avg(x[i] for j,x in enumerate(slot) if j != r) for i in index] for slot in draws]
        weights = list(map(avg,two))
        third = [[slot[r][i] for i in index] for slot in draws]
        held.append(avg(choose(s,v) for s,v in zip(zip(*two),zip(*third))))
        const.append(choose(weights,list(map(avg,third))))
    failed = [sum(x[i] == -100 for i in index) for slot in draws for x in slot]
    return dict(set=full, fixed=fixed, gain=full-fixed, held_set=avg(held), held_fixed=avg(const),
                held_gain=avg(held)-avg(const), single_draw=avg(means), failures=sum(failed),
                failed_programs=sum(n>0 for n in failed),
                train_choice=choose(train,means) if train is not None else avg(means))


def metrics(draws, fresh=None, train=None):
    check(len(draws)==3 and all(len(x)==3 for x in draws) and
          all(len(x)==120 and all(map(isfinite,x)) for slot in draws for x in slot), "Bad draw grid")
    by, slot_stats = {}, []
    for i, f in enumerate(F):
        # Readout is grouped by problem, while design and selection are interleaved.
        old = [avg(v[i::3]) for v in train] if train else None
        by[f] = scores(draws,range(40*i,40*i+40),old)
        if fresh is not None:
            repl = [[avg(v[i::3]) for v in slot] for slot in fresh]
            new = list(map(avg,repl))
            by[f].update(selection_fresh=avg(new), slot_sd=avg(map(stdev,repl)))
            if old is not None:
                by[f].update(selection_train=avg(old), selection_gap=avg(new)-avg(old),
                             slot_abs_shift=avg(abs(a-b) for a,b in zip(old,new)))
            slot_stats.append(dict(problem=f, training=old, fresh=repl))
    result = {}
    for k in by["tsp"]:
        values = [by[f][k] for f in F]
        result[k] = sum(values) if k in ("failures","failed_programs") else avg(values)
    return dict(result, by_problem=by, selection_by_slot=slot_stats)


@lru_cache(maxsize=400)
def implementation(seed, role, j, text):
    tag = f"impl/{role}/{seed}/{j:03d}/" + digest(text)[:24]
    rec = read(D / (tag+".json"))
    check(rec["tag"] == tag and rec["skill"] == text and len(rec["selection"])==36
          and all(map(isfinite,rec["selection"])), "Wrong implementation " + tag)
    for f in F:
        for n in (1,2):
            request = read(D / "requests" / tag / "inner" / f / f"{n}.json")["request"]
            key = int(digest(["dec14-match-v1",seed,role,j,f,n])[:7],16)
            check((request["seed"],request["model"],request["temperature"],request["max_tokens"]) ==
                  (key, MODEL, .7, 2200), "Mismatched draft seed or model " + tag)
    return tag, rec["selection"]


def train_vectors(seed, spec, texts, starter):
    init, b, k, arm = spec
    folder = Q/"runs"/str(seed)/init/arm
    if not b:
        check(texts == [starter]*3, "Changed starter")
        return None, []

    def load(tag, text):
        j = int(tag.split("/")[3])
        real, v = implementation(seed,"train",j,text)
        check(0 <= j < b and tag == real, "Unmatched training draw")
        return v

    groups=[]
    if arm == "set":
        rounds = [read(folder/f"g{i}.json") for i in range(b//6)]
        members = {m["id"]:m for step in rounds for m in step["members"]}
        check(len(members)*2==b and rounds[-1]["texts"]==texts and
              rounds[-1]["budget"]==b and members["s01"]["skill"]==starter, "Wrong set export")
        for idx, text in zip(rounds[-1]["ids"],texts):
            m = members[idx]
            check(m["skill"] == text and len(m["cache_tags"]) == 2, "Mismatched member")
            groups.append([load(t,text) for t in m["cache_tags"]])
    else:
        for j in range(k):
            p = folder / f"b{b}-k{k}" / str(j)
            data = read(p/"final.json")
            text = texts[j]
            if arm == "opt":
                check((p/"initial.md").read_text()==starter and data["skill"]==text, "Wrong opt start or end")
                history=read(p/"history.json")
                check(len(history)==b//k and history[-1]["tag"]==data["cache_tag"], "Wrong SkillOpt horizon")
                tags = [data["cache_tag"]]
            else:
                log = data["log"]
                check(len(log)==b//k and data["text"]==text and log[0]["sha"]==digest(starter),
                      "Wrong adapter start, budget or export")
                if arm == "evo":
                    tags = [row["cache_tag"] for row in log if row.get("sha")==digest(text)]
                    check(len(tags)==1,"Ambiguous EvoSkill export")
                else:
                    hist = read(p/"trace-history.json")
                    winner = hist["winner"]
                    prior = len(hist["records"])
                    chosen = log[:prior] if winner==0 else [log[prior+winner-1]]
                    tags = [row["cache_tag"] for row in chosen]
            groups.append([load(t,text) for t in tags])
    if k==1:
        groups *= 3
    check(len(groups)==3,"Expected three readout slots")
    return [list(map(avg,zip(*group))) for group in groups], list(map(len,groups))


def cell(seed, group):
    init,b,k,arm = GROUPS[group]
    name = f"{seed}-{group}.json"
    frozen, results = Q/"frozen"/name, Q/"scores"/name
    if not frozen.exists():
        check(not results.exists(), "Scores without a frozen export")
        p = Q/"runs"/str(seed)/init/arm
        if arm!="set":
            p = p/f"b{b}-k{k}"
        return dict(status="training" if p.exists() else "pending")
    texts=read(frozen)
    check(len(texts)==3 and all(isinstance(t,str) and t.strip() for t in texts), "Invalid exports")
    unique = len(set(texts))
    check(k==3 or unique==1, "Single-chain readout has multiple texts")
    info=dict(n_slots=3,n_unique=unique,repeated_text=unique==1)
    if not results.exists():
        return dict(info,status="frozen")
    out=read(results)
    check(out["hash"]==digest(texts) and len(out["rows"])==9, "Score hash/count mismatch")
    rows = out["rows"]
    for j,row in enumerate(rows):
        key,selection = implementation(seed,"readout",j,texts[j//3])
        check(row["tag"]==key and row["selection"]==selection,"Wrong paired readout")
        expected = [f"confirm-{F[i//40]}-{1+i%40:02d}" for i,x in enumerate(row["scores"]) if x==-100]
        check(expected==[e["case"] for e in row["errors"]], "Invalid case order or failure count")
    def grid(key):
        return [[row[key] for row in rows[i:i+3]] for i in (0,3,6)]
    train,counts=train_vectors(seed,GROUPS[group],texts,STARTS[init])
    return dict(info,status="complete",training_draws_per_slot=counts,
                **metrics(grid("scores"), grid("selection"), train))


def summary(rows, keys, paired=False):
    out = dict(mean={},sd={})
    if paired:
        out["wtl"] = {}
    for k in keys:
        if not rows or not all(k in r for r in rows):
            continue
        vs=[r[k] for r in rows]
        out["mean"][k]=avg(vs)
        out["sd"][k]=stdev(vs) if len(vs)>1 else None
        if paired:
            out["wtl"][k]=[sum(x>EPS for x in vs),sum(abs(x)<=EPS for x in vs),sum(x< -EPS for x in vs)]
    return out


def aggregate(first,second=None):
    pairs=second is not None
    seeds=[s for s in SEEDS if first[s]["status"]=="complete" and
           (not pairs or second[s]["status"]=="complete")]
    def items(f=None):
        def get(x):
            return x if f is None else x["by_problem"][f]
        if not pairs:
            return [get(first[s]) for s in seeds]
        rows=[]
        for s in seeds:
            a,b=get(first[s]),get(second[s])
            rows.append({k:a[k]-b[k] for k in ALL if k in a and k in b})
        return rows
    pooled=items()
    ans=dict(n=len(seeds), seeds=seeds, **summary(pooled, ALL if pairs else ALL+("n_unique",),pairs))
    if seeds:
        ans["by_problem"]={f:summary(items(f),ALL,pairs) for f in F}
    if pairs:
        ans["by_seed"]=dict(zip(seeds,pooled))
    return ans


def pairs():
    for group,(init,b,k,arm) in GROUPS.items():
        if arm=="unchanged":
            continue
        yield group,init+"-unchanged"
        if arm!="set":
            yield f"{init}-{b}-3-set",group
        if k==1:
            yield f"{init}-{b}-3-{arm}",group
        if b==72:
            yield group,f"{init}-36-3-{arm}"
        if init!="simple":
            yield group,f"simple-36-3-{arm}"


def write_out(data):
    guard()
    columns=["seed","group","starter","budget","exports_planned","method","status",
             "n_slots","n_unique","repeated_text", *ALL,
             *(f+"_"+key for f in F for key in ALL),"error"]
    with tempfile.NamedTemporaryFile("w", dir=D,delete=False,newline="") as fh:
        w=csv.DictWriter(fh, fieldnames=columns,extrasaction="ignore")
        w.writeheader()
        for group,(init,b,k,arm) in GROUPS.items():
            for s,v in data["cells"][group].items():
                flat={f+"_"+k:x for f,row in v.get("by_problem",{}).items() for k,x in row.items()}
                w.writerow(dict(seed=s,group=group,starter=init,budget=b,exports_planned=k,method=arm,**v,**flat))
    Path(fh.name).replace(D/"outer_scores.csv")
    with tempfile.NamedTemporaryFile("w",dir=D,delete=False) as fh:
        json.dump(data,fh,allow_nan=False,indent=1)
    Path(fh.name).replace(D/"outer_summary.json")


def main():
    global MODEL,STARTS
    guard()
    manifest=read(Q/"manifest.json")
    check(manifest["seeds"]==list(SEEDS) and len(set(manifest["panels"].values()))==len(SEEDS),
          "Unexpected seed or panel assignment")
    check(manifest["training"]==digest(read(D.parent/"instances.json")), "Unexpected design panel")
    MODEL,STARTS=manifest["model"],manifest["starting"]
    cells={group:{} for group in GROUPS}
    errors=[]
    for g in GROUPS:
        for s in SEEDS:
            try:
                cells[g][s]=cell(s,g)
            except (ValueError,KeyError,IndexError,TypeError,OSError) as exc:
                errors.append((g,s,str(exc)))
                cells[g][s]={"status":"error","error":str(exc)}
    aggregates={g:aggregate(v) for g,v in cells.items()}
    paired={a+" minus "+b:aggregate(cells[a],cells[b]) for a,b in pairs()}
    n=sum(x["n"] for x in aggregates.values())
    data=dict(complete=n,planned=len(SEEDS)*len(GROUPS),errors=errors,panels=manifest["panels"],
              notes=[
                  "Development data. Each seed has its own 120 cases. SD across seeds combines training and panel variation.",
                  "Only complete cells contribute. A contrast uses identical seed IDs on both sides. SD is undefined for n < 2.",
                  "Every readout uses three slots, each with three searches per problem. A one-chain export or unchanged S0 repeats one text in all three slots. Its gain can reflect search variation alone.",
                  "Set averages draws before maximizing by instance. Fixed picks one slot per problem in hindsight. Gain is set minus fixed. Held metrics pick on two draws and score the third, rotating all three ways and averaging ties.",
                  "Single_draw averages all searches with no choice. Train_choice picks the slot with highest original training selection mean per problem, averaging ties. Unchanged has no training, so all slots are equivalent.",
                  "Failures count invalid case results out of 1080 per seed. Failed_programs counts retained programs failing on one or more cases out of 27. Both use the full -100 penalty. WTL gives positive, zero and negative differences. Fewer failures is better.",
                  "Selection_train and selection_fresh average retained-slot means on the SAME 36 selection cases. Gap is fresh minus train. Slot_abs_shift averages absolute changes over slot and family. Slot_sd averages fresh between-search sample SD over slot and family.",
                  "Training_draws_per_slot reports the evidence for each slot. Repeated slots in a one-chain control reuse that chain's training evidence. No training scores are used in the set or fixed metrics."],
              cells=cells,aggregates=aggregates,paired=paired)
    write_out(data)
    print("Readouts",n,"of",data["planned"],"complete. Errors",len(errors))
    for v in errors:
        print(v)
    if errors:
        raise SystemExit(1)


def self_test():
    guard()
    # Two complementary specialists. Slot 3 is always suboptimal.
    first = [10,0]*60
    second = [0,10]*60
    grid = [[r]*3 for r in (first,second,[4]*120)]
    panel = [[10,0,0]*12,[0,10,0]*12,[0,0,10]*12]
    t = metrics(grid, [[x]*3 for x in panel], panel)
    check((t["set"],t["fixed"],t["gain"],t["held_gain"])==(10,5,5,5),"Complementarity")
    check(t["by_problem"]["bp"]["train_choice"]==4 and t["by_problem"]["tsp"]["train_choice"]==5,
          "Selection column order")
    check(t["selection_gap"]==0 and t["slot_sd"]==0,"Same panel comparison")
    # One lucky draw amid ties must not survive the two-choose-one recheck.
    z = [0]*120
    q = metrics([[first,z,z],[second,z,z],[z,z,z]])
    check(q["gain"]>0 and abs(q["held_gain"])<EPS,"Held-out tie rule")
    check(abs(q["single_draw"]-10/9)<EPS,"Single draw")
    # Missing run on both sides of a paired comparison must not cause seed mixing.
    a,b,c=SEEDS
    ok=dict(t,status="complete",n_unique=3)
    partial={"status":"pending"}
    contrast=aggregate({a:ok,b:ok,c:partial},{a:partial,b:dict(ok,set=8),c:ok})
    check(contrast["seeds"]==[b] and contrast["mean"]["set"]==2 and
          contrast["sd"]["set"] is None,"Partial seed pairing")
    check(all(a in GROUPS and b in GROUPS for a,b in pairs()),"Contrast IDs")
    base=D.parent/"lace-rounds-v1"
    raw=read(base/"scores.json")["rows"]
    expected=read(base/"results.json")["by_seed"]
    count=0
    for s,team in read(base/"frozen.json")["teams"].items():
        for name,slots in team["tags"].items():
            x=metrics([[raw[tag]["scores"] for tag in g] for g in slots])
            old=expected[s][name]
            for k,key in zip(MAIN[:6]+("failures",),("U","fixed","within","absolute","fixed_3rd","redraw","invalid")):
                check(abs(x[k]-old[key])<EPS,f"Archive mismatch {s}/{name}/{k}")
            check(all(abs(x["by_problem"][f]["set"]-old[f])<EPS for f in F),"Problem grouping")
            count+=1
    print("Synthetic checks passed. Matched",count,"archived seed/method cells.")


if __name__=="__main__":
    if sys.argv[1:]==["--check"]:
        self_test()
    elif not sys.argv[1:]:
        main()
    else:
        raise SystemExit("usage: python3 -B outer_summary.py [--check]")
