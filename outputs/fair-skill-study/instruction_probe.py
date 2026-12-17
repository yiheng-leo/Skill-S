"""Design-only paired experiment. Each call uses the same ordinary evaluator."""
import re, statistics as st, json
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from skills_train import ROOT, write_json, FAMILIES
import fair_shared as E

OUT=ROOT/'wiki-study'/'detail'
# These are hand-specified hypotheses distilled from previous CS/LS design data only.
def version(which,level):
    first=('each edge once' if which=='complete' else 'the first edge twice and each other edge once')
    fit=('use the tightest feasible fit' if which=='complete' else
         'minimize the largest adjacent gap among sorted visible remaining spaces after placement including zero and the fresh option, breaking ties by tighter fit')
    compact=f"""Simulate every possible first move through greedy completion when all unfinished work is visible. Take the first move of the cheapest completion, counting {first}, including the final return. Replan each step. With limited loads, do this only at the origin, reloading there whenever nothing fits in simulation. Away, go to the nearest feasible job. For unknown arrivals prefer existing feasible containers, then {fit}. Break ties by smallest index."""
    if level=='short':return compact
    detail=f"""Use lookahead based on how much unfinished work is visible. Implement the following decision rule exactly, with deterministic ties by smallest index.
When a list of pending destinations is available, choose one next destination. With no load limit consider all pending destinations at every step. With a load limit the visible list is filtered. At the origin you can see all remaining jobs and the current capacity is the full load. Elsewhere do not infer hidden jobs. Away from the origin under this limit, just take the nearest feasible job.
For a full view:
1. Try every possible first job j in a fresh private copy of the visible pending jobs. Add the distance to j, remove j, pay its demand if relevant, and start simulation from j.
2. Until no jobs remain, go to the feasible remaining job with least distance from the simulated position. Update distance, position, pending jobs and available capacity. If no pending job fits, go back to the origin, pay this distance, restore the saved full load, then continue with the same pending list.
3. Include the return from the last job to the origin. Rank by total distance counting {first}. Execute only the first action of the minimum cost simulation. Compute again on the next call.
When future arrivals are unknown, never fabricate them. Prefer a feasible existing container to opening a fresh one. Among allowed actions {fit}. Return scores with the best option highest."""
    if level=='detailed':return detail
    assert level=='checks'
    return detail+"""
Before submitting, check these invariants in your reasoning. Never edit the input. Each simulation must remove one pending job on each service step. A reset is legal only when no pending job fits. The origin is never a job. Do not truncate the search, add a new penalty, or apply a second greedy override. The loop gives a cost for every first choice, and only that first choice is executed. With unknown arrivals, the last candidate is fresh. Handle the case where it is the only choice. Preserve output length and input order. Keep these decisions unchanged when revising code."""
POLICIES=('complete','weighted'); LEVELS=('short','detailed','checks')
DRAWS=range(1,6)
def tag(w,l,r):return f'fair-instruct/{w}/{l}/{r}'
def run():
    OUT.mkdir(parents=True,exist_ok=True)
    plan=dict(texts={w:{l:version(w,l) for l in LEVELS} for w in POLICIES},
              repetitions=list(DRAWS),design=E.digest(E.CASES['design']),change='content specificity, not length alone',
              endpoints='Mean retained score on 84 design cases, sd across 5 paired draws per policy, first draft, errors. No test or selection scores consulted.')
    def lock_json(p,d):
        if p.exists():assert json.loads(p.read_text())==d
        else:write_json(p,d)
    lock_json(OUT/'plan.json',plan)
    def job(tup):
        w,l,r=tup
        rec=E.evaluate(tag(w,l,r),version(w,l))
        print(w,l,r,round(st.mean(rec['design']),3),flush=True)
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(job,[(w,l,r) for r,w,l in product(DRAWS,POLICIES,LEVELS)]))
    report()
def report():
    data={}
    for w,l in product(POLICIES,LEVELS):
        rows=[]
        for r in DRAWS:
            p=ROOT/'records'/(tag(w,l,r)+'.json')
            if not p.exists():continue
            rec=json.loads(p.read_text())
            assert rec['skill']==version(w,l)
            rows.append(dict(rep=r,mean=st.fmean(rec['design']),
               by_family={f:st.fmean(rec['design'][j::3]) for j,f in enumerate(FAMILIES)},
               invalid=sum(x==-100 for x in rec['design']),
               h1=st.fmean(st.fmean(rec['trials'][f][0]['design']) for f in FAMILIES),
               h2=st.fmean(st.fmean(rec['trials'][f][1]['design']) for f in FAMILIES)))
        if not rows:continue
        v=[x['mean'] for x in rows]
        summary=dict(mean=st.fmean(v),sd=st.stdev(v) if len(rows)>1 else None,
            h1=st.fmean(x['h1'] for x in rows),h2=st.fmean(x['h2'] for x in rows),
            invalid=sum(x['invalid'] for x in rows),
            by_family={f:st.fmean(x['by_family'][f] for x in rows) for f in FAMILIES},
            n=len(rows),words=len(version(w,l).split()))
        print(w,l,summary)
        data[w+'-'+l]=dict(summary=summary,rows=rows)
    if len(data)==6 and all(len(d['rows'])==5 for d in data.values()):
        write_json(OUT/'scores.json',data)
if __name__=='__main__':
    import sys
    if 'report' in sys.argv:report()
    else:run()
