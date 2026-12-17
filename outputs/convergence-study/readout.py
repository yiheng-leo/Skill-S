"""Freeze whole portfolios by selection performance, then inspect their test scores."""
import hashlib
import json
import math
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shared import score_audit, evaluate

ROOT=Path(__file__).resolve().parent
SEEDS=(42,43,44)
METHODS=('Skill-S','SkillOpt','Fixed text')
def load(path):return json.loads(path.read_text())
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.part');tmp.write_text(json.dumps(obj,indent=1,allow_nan=False));tmp.replace(path)
def oracle(rows):
    assert rows and len(set(map(len,rows)))==1
    return [max(xs) for xs in zip(*rows,strict=True)]
def pick(pool):
    return st.mean(oracle([x['selection'] for x in pool]))
def portfolios(method,seed):
    if method=='Skill-S':
        data=load(ROOT/'skills'/f'{seed}-sequential.json')
        docs={r['id']:r for r in data['candidates']}
        assert len(docs)==21
        return [[docs[i] for i in h['retained']] for h in data['history'][2::3]]
    if method=='Fixed text':
        rows=load(ROOT/'control'/f'{seed}.json')
        assert len(rows)==21
        return [[r['retained'] for r in rows[i:i+3]] for i in range(0,21,3)]
    records=load(ROOT/'opt'/f'seed-{seed}'/'history.json')
    if isinstance(records,dict):records=records['history']
    assert len(records)==21
    return [[next(r for r in records if r['step']==g and r['slot']==s) for s in range(3)] for g in range(7)]

def freeze():
    frozen={};curves={}
    for m in METHODS:
        frozen[m]={};curves[m]={}
        for seed in SEEDS:
            pools=portfolios(m,seed)
            scores=list(map(pick,pools))
            best=scores.index(max(scores))
            curves[m][str(seed)]=scores
            frozen[m][str(seed)]=dict(round=best,docs=[{k:r[k] for k in ('skill','sources','design','selection')} for r in pools[best]])
    for seed in SEEDS:
        assert max(curves[m][str(seed)][0] for m in METHODS)-min(curves[m][str(seed)][0] for m in METHODS)<1e-8
    p=ROOT/'frozen.json'
    if p.exists():assert frozen==load(p)
    else:save(p,frozen)
    save(ROOT/'curves.json',curves)

def fresh_record(doc,seed):
    digest=hashlib.sha256(doc['skill'].encode()).hexdigest()[:24]
    return evaluate(f'readout/{seed}/{digest}',doc['skill'])
def metrics(v):
    env=oracle(v)
    single=max(map(st.mean,v)); avg=st.mean(env)
    return dict(mean=avg,best_single=single,complement=avg-single,
                weakest=st.mean(sorted(env)[:math.ceil(.2*len(env))]),
                family=[st.mean(env[j::3]) for j in range(3)],per_case=env,members=v)
def read_one(arg):
    method,seed,docs=arg
    path=ROOT/'readout'/f'{method.replace(" ","-")}-{seed}.json'
    if path.exists():return
    frozen=metrics([score_audit(d) for d in docs])
    fresh=metrics([score_audit(fresh_record(d,seed)) for d in docs])
    save(path,dict(method=method,seed=seed,frozen=frozen,fresh=fresh))
if __name__=='__main__':
    freeze()
    if 'freeze' not in sys.argv[1:]:
        with ThreadPoolExecutor(3) as ex:list(ex.map(read_one,[(m,s,x['docs']) for m,d in load(ROOT/'frozen.json').items() for s,x in d.items()]))
