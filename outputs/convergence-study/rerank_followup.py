"""Calibrate archive selection and evaluate frozen trios on a separate deterministic case panel."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
import hashlib, json, statistics as st
import shared as h
from readout import metrics
ROOT=h.ROOT
OUT=ROOT/'rerank'
METHODS=('Skill-S','SkillOpt-paper')
SEEDS=(42,43,44)
GROUPS=('original','shortlist-original','shortlist-calibrated')
def load(p):return json.loads(p.read_text())
def persist(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if load(p)!=x:raise ValueError('Inconsistent frozen artifact '+str(p))
    else:h.save(p,x)
def key(text):return hashlib.sha256(text.encode()).hexdigest()[:24]
def envelope(vectors):
    return [max(row) for row in zip(*vectors,strict=True)]
def choose(texts,scores):
    return list(max(combinations(texts,3),key=lambda triple:st.mean(envelope([scores[t] for t in triple]))))
def materials(method,seed):
    if method=='Skill-S':
        archive=load(ROOT/'skills'/f'{seed}-sequential.json')['candidates'][:21]
        chosen=load(ROOT/'frozen.json')[method][str(seed)]['docs']
    else:
        base=ROOT/'opt-full'/f'seed-{seed}'
        chains=[load(base/f'chain-{i}'/'history.json')[:7] for i in range(3)]
        archive=[r['candidate_result'] for g in range(7) for c in chains if (r:=c[g])['candidate_result']]
        chosen=load(base/'frozen.json')['21']['docs']
    seen={}
    for r in archive:seen.setdefault(key(r['skill']),r)
    texts=list(seen)
    picked=[]
    while len(picked)<6:
        def priority(t):
            family=[seen[k]['selection'] for k in picked+[t]]
            return st.mean(envelope(family)),st.mean(seen[t]['selection'])
        picked.append(max((t for t in texts if t not in picked),key=priority))
    original=[key(r['skill']) for r in chosen]
    if any(t not in seen for t in original):raise ValueError('Initial portfolio not found in archive')
    return dict(unique=len(seen),short=picked,original=original,
                texts={t:seen[t]['skill'] for t in dict.fromkeys(picked+original)},
                previous={t:seen[t]['selection'] for t in picked})
def calibrate(seed,t,text,rep):
    tag=f'followup-calibration/{rep}/{seed}/{t}'
    return h.evaluate(tag,text,'single')['selection']
def field():
    cases=[]
    for i in range(24):
        g=i%2;n=(i//2)%2
        for f in h.FAMILIES:
            s=int(h.digest(['skill-s-followup-20261211-v1','confirm',f,i])[:12],16)
            if f=='tsp':
                label=('uniform','clustered')[g]
                inst=h.benchmarks.tsp((20,36)[n],seed=s,distribution=label)
            elif f=='cvrp':
                label=('normal-capacity','tight-capacity')[g]
                inst=h.benchmarks.cvrp((16,28)[n],seed=s,capacity=(40,18)[g])
            else:
                label=('small-items','larger-items')[g]
                inst=h.benchmarks.bin_packing((40,64)[n],seed=s,scale=(32,58)[g])
            cases.append(dict(inst,group=label,id=f'followup-{f}-{i+1:02d}'))
    used={x['seed'] for split in h.CASES.values() for x in split}
    assert len({i['seed'] for i in cases})==72 and not used.intersection(i['seed'] for i in cases)
    return cases
def freeze():
    banks={m:{str(seed):materials(m,seed) for seed in SEEDS} for m in METHODS}
    persist(OUT/'shortlists.json',banks)
    jobs={(seed,t,rep):bank['texts'][t] for m in METHODS for seed in SEEDS
          for bank in [banks[m][str(seed)]] for t in bank['short'] for rep in (1,2)}
    def work(k):return calibrate(k[0],k[1],jobs[k],k[2])
    with ThreadPoolExecutor(4) as pool:cal=dict(zip(jobs,pool.map(work,jobs)))
    frozen={}
    for m in METHODS:
        frozen[m]={}
        for seed in SEEDS:
            b=banks[m][str(seed)]
            new={t:[st.mean(row) for row in zip(cal[seed,t,1],cal[seed,t,2],strict=True)] for t in b['short']}
            frozen[m][str(seed)]={GROUPS[0]:b['original'],GROUPS[1]:choose(b['short'],b['previous']),GROUPS[2]:choose(b['short'],new)}
    persist(OUT/'frozen.json',frozen)
    return banks,frozen
def new_score(cases,srcs):
    per=[]
    for i,f in enumerate(h.FAMILIES):
        panel=cases[i::3]
        path=OUT/'scores'/(h.digest([srcs[f],panel])+'.json')
        with h._lock_file(ROOT/'locks'/('followup-'+path.stem)):
            if not path.exists():
                raw=h.execute(srcs[f],panel) if srcs[f] else [{'error':'no valid code'} for c in panel]
                scores=[100*(h.evaluation.reference_cost(c)/r['cost']-1) if 'cost'in r else h.INVALID for c,r in zip(panel,raw,strict=True)]
                persist(path,dict(scores=scores,raw=raw))
        per.append(load(path)['scores'])
    return [v for triple in zip(*per,strict=True) for v in triple]
def confirmation(banks,frozen):
    cases=field()
    persist(OUT/'instances.json',cases)
    jobs={(int(seed),t,rep):banks[m][seed]['texts'][t] for m,data in frozen.items()
          for seed,groups in data.items() for team in groups.values() for t in team for rep in (1,2)}
    plan={}
    plan_file=OUT/'implementation-paths.json'
    locked_plan=load(plan_file) if plan_file.exists() else {}
    for k in jobs:
        seed,t,rep=k
        old=('readout/' if rep==1 else 'readout-repeat/2/')+f'{seed}/{t}'
        new=f'followup-testgen/{rep}/{seed}/{t}'
        plan[k]=locked_plan.get('/'.join(map(str,k)),old if (ROOT/'records'/(old+'.json')).is_file() else new)
    persist(OUT/'implementation-paths.json',{'/'.join(map(str,k)):p for k,p in plan.items()})
    def work(k):
        r=h.evaluate(plan[k],jobs[k],'sequential')
        return new_score(cases,r['sources'])
    with ThreadPoolExecutor(4) as pool:results=dict(zip(jobs,pool.map(work,jobs)))
    out={}
    for m,data in frozen.items():
        out[m]={}
        for seed,groups in data.items():
            out[m][seed]={}
            for which,team in groups.items():
                avg=[[st.mean(pair) for pair in zip(results[int(seed),t,1],results[int(seed),t,2],strict=True)] for t in team]
                met=metrics(avg)
                met['test_generation_tags']=[plan[int(seed),t,k] for t in team for k in (1,2)]
                out[m][seed][which]=met
    persist(OUT/'scores.json',out)
if __name__=='__main__':
    banks,teams=freeze()
    confirmation(banks,teams)
