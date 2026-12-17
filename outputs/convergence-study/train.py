"""Train a three-skill portfolio with local and complementary search.

Each generation proposes from the same parent set. The selection curve updates
as the three new candidates finish in slot order. Only the survivors after the
third proposal become parents. All scores used here are from development data.
"""
import argparse
import json
import random
from itertools import combinations
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parent
FAMILIES = ("TSP", "CVRP", "bin packing")
SIZE = 3
STARTERS = json.loads((ROOT / "starters.json").read_text())
SYSTEM = ("You are designing a reusable skill that will guide another agent to write a constructive heuristic. "
          "Return the skill text only, in English, in at most 130 words. Give one actionable common procedure, "
          "explain why its decision rule helps and where it could fail. Use a single coherent skill for all tasks; "
          "do not divide it into TSP, routing, or packing sections. Do not output code or evaluation scores.")

def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, allow_nan=False))
    tmp.replace(path)

def envelope(pool):
    return [max(row) for row in zip(*(m["selection"] for m in pool), strict=True)]

def select(pool):
    remaining = pool[:]
    chosen = []
    while remaining and len(chosen) < SIZE:
        member = max(remaining, key=lambda m: (fmean(envelope(chosen+[m])), fmean(m["selection"])))
        chosen.append(member)
        remaining.remove(member)
    return chosen

def means(vector):
    return ", ".join(f"{name} {fmean(vector[i::3]):+.1f}" for i,name in enumerate(FAMILIES))

def evidence(member, population):
    remaining = [m for m in population if m["id"] != member["id"]]
    current = envelope(population)
    others = envelope(remaining)
    additions = [x-y for x,y in zip(current,others,strict=True)]
    return (f"{member['skill']}\nMeasured mean score by problem: {means(member['selection'])}. "
            f"Average contribution when added to the other retained skills: {means(additions)}.")

def proposal(seed, gen, slot, parents, cases):
    rng = random.Random(f"{seed}/{gen}/{slot}")
    pairs = list(combinations(parents,2))
    rng.shuffle(pairs)
    # Alternate the third operator across generations, keeping both present.
    op = ("CS","LS","CS" if gen%2 else "LS")[slot]
    baseline = envelope(parents)
    hard = sorted(range(len(baseline)),key=baseline.__getitem__)[:6]
    weak = ", ".join(f"{FAMILIES[i%3]} {cases[i]['group']} case {i//3+1} ({baseline[i]:+.1f})" for i in hard)
    context = ("Higher normalized scores are better. The current portfolio mean scores, taking the best "
               f"member separately on each case, are {means(baseline)}. Its six lowest case scores are {weak}. "
               "Individual case IDs only identify observations; avoid rules based on those IDs.\n")
    if op=="CS":
        # Compare performance profiles and sample complementary parent pairs.
        pairs.sort(key=lambda p: fmean(abs(a-b) for a,b in zip(p[0]["selection"],p[1]["selection"],strict=True)), reverse=True)
        group=rng.choices(pairs,weights=[3,2,1])[0]
        instruction=("Generate a distinct skill with a different action-ranking principle for the instances the portfolio "
                     "covers poorly. Identify a decision a heuristic following this new principle would change. "
                     "You may draw on either parent's guidance.")
    else:
        ranked=sorted(parents,key=lambda m: fmean(m["selection"]),reverse=True)
        group=[rng.choices(ranked,weights=[3,2,1])[0]]
        instruction=("Improve this parent skill by revising a specific decision, such as how the agent compares close "
                     "actions. Preserve the central principle and explain when the revised rule applies.")
    if op=="CS" and slot==2:
        instruction+=" Consider the remaining options after a commitment and use a mechanism different from simply tuning weights."
    texts="\n\n".join(f"Parent {m['id']}: {evidence(m,parents)}" for m in group)
    return op,[m["id"] for m in group],context+texts+"\n\n"+instruction

def concrete_feedback(population,parent_ids,cases):
    scores=envelope(population)
    rank=sorted(range(len(scores)),key=scores.__getitem__)
    by_id={m['id']:m for m in population}
    parents=[by_id[k] for k in parent_ids]
    columns=list(dict.fromkeys(rank[:3]+rank[-2:]))
    rows=[]
    for idx in columns:
        case=cases[idx]
        family=case['family']
        size=len(case['items'] if family=='bp' else case['coordinates'])
        if family=='cvrp':size-=1
        score_parts=', '.join(f"{m['id']} {m['selection'][idx]:+.2f}" for m in population)
        rows.append(f"{family}, {case['group']}, size {size}: current skills {score_parts}; reference=0 (higher is better).")
    excerpts=[]
    groups=[cases[i]['family'] for i in rank]
    if len(parents)==1:
        # Compare the LS parent's implemented ranking in two family contexts.
        distinct=list(dict.fromkeys(groups))
        examples=[(parents[0],f) for f in distinct[:2]]
    else:
        examples=[(parent,groups[0]) for parent in parents]
    for parent,f in examples:
        code=parent['sources'][f]
        relevant=[line.strip() for line in code.splitlines()
                  if any(word in line.lower() for word in ('return ','score','best','priority','cost','key=','gain','rank')) and not line.strip().startswith('#')]
        snippet='\n'.join(relevant[-14:])[-1400:] if relevant else code[-600:]
        excerpts.append(f"{parent['id']} {f} implemented decision lines:\n{snippet or '(invalid implementation)'}")
    return ('\nObserved easy and difficult cases:\n'+'\n'.join(rows)+'\nRecorded parent implementations:\n'+'\n'.join(excerpts)+
            '\nSelect one observed weakness and change a ranking decision the current code would make. In the returned skill, include a short task-neutral example comparing two feasible options and say which should rank higher. For a refinement preserve the main principle and change at most one comparison or tie rule. Supply the generic skill itself.')

def train(seed,mode,rounds,variant='standard',extension=False):
    import shared
    path=ROOT / "skills" / f"{seed}-{mode}{'-'+variant if variant!='standard' else ''}.json"
    primary=path
    if extension:
        path=ROOT/"extensions"/f"{seed}.json"
    n_total=SIZE*(rounds+1)
    state=json.loads(path.read_text()) if path.exists() else {
        "seed":seed, "mode":mode, "variant":variant, "slots":SIZE,"candidates":[],"history":[],
        "rounds":rounds,"score_direction":"higher","final":[],"best":[]}
    if extension and not path.exists():
        state=json.loads(primary.read_text())
        if len(state['history'])!=21:raise RuntimeError("Extension requires the 21-evaluation primary checkpoint")
        state.update(rounds=rounds,extension=True)
    if state.get('stop_reason'):return
    if state["rounds"]!=rounds: raise ValueError("Refusing to mix two configured budgets.")
    def stop():
        completed=[r for r in state['history'] if r['slot']==SIZE-1]
        if not extension or len(completed)<7:return False
        scores=[max(x['selection_mean'] for x in completed[:k+1]) for k in range(len(completed))]
        change=scores[-1]-scores[-3]
        if change<.5 or len(completed)==rounds+1:
            state.update(stop_reason=('flat from start' if scores[-1]-scores[0]<.5 else 'plateau over two rounds') if change<.5 else 'round limit',
                         stop_round=len(completed)-1,last_two_round_gain=change)
            save(path,state)
            return True
        return False
    if stop():return
    for i in range(len(state["candidates"]),n_total):
        gen,slot=divmod(i,SIZE)
        seen={m["id"]:m for m in state["candidates"]}
        old=[] if gen==0 else [seen[key] for key in state["history"][gen*SIZE-1]["retained"]]
        if gen==0:
            op,parents,skill="init",[],STARTERS[slot]
            tag=f"initial/{seed}/{slot}" if mode=="sequential" else f"discovery/{mode}/initial/{seed}/{slot}"
        else:
            op,parents,prompt=proposal(seed,gen,slot,old,shared.CASES["selection"])
            if variant=='tracefeedback':
                prompt+=concrete_feedback(old,parents,shared.CASES['selection'])
            tag=f"skills/{seed}-{mode}"+("-"+variant if variant!="standard" else "")+f"/member-{i+1:02d}"
            skill=shared.llm(tag+"/propose",prompt,system=SYSTEM)
            if not skill.strip(): raise ValueError(f"Empty skill at {tag}.")
        result=shared.evaluate(tag,skill,mode=mode)
        member={"id":f"s{i+1:02d}","generation":gen,"slot":slot,"operator":op,"parents":parents,
                "eval_tag":tag,"skill":skill,**{k:result[k] for k in ("design","selection","sources")}}
        state["candidates"].append(member)
        chosen=select(old+state["candidates"][gen*SIZE:])
        score=fmean(envelope(chosen))
        prior=state["history"][-1] if state["history"] else None
        ids=[m["id"] for m in chosen]
        best_ids,best_score=ids,score
        if prior and prior["best_mean"]>=score:
            best_ids,best_score=prior["best_ids"],prior["best_mean"]
        state["history"].append({"evaluations":i+1,"generation":gen,"slot":slot,"retained":ids,
            "selection_mean":score,"best_ids":best_ids,"best_mean":best_score,
            "candidate_mean":fmean(result["selection"])})
        state["final"]=ids
        if slot==SIZE-1:
            completed=[r for r in state["history"] if r["slot"]==SIZE-1]
            state["best"]=max(completed,key=lambda r:r["selection_mean"])["retained"]
        save(path,state)
        print(f"seed={seed} {mode} {i+1}/{n_total} {op} portfolio={score:.3f}",flush=True)
        if slot==SIZE-1 and stop():return

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed",type=int)
    parser.add_argument("mode",choices=("sequential","restart"))
    parser.add_argument("rounds",type=int)
    parser.add_argument("--variant",choices=("standard","tracefeedback"),default="standard")
    args=parser.parse_args()
    train(args.seed,args.mode,args.rounds,args.variant)
