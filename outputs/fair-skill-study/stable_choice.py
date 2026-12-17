"""Matched development rerun. Change which three documents survive, no text edits."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
from functools import lru_cache
from itertools import combinations, product
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from pathlib import Path
from statistics import fmean
import numpy as np
import hashlib, json, sys, shutil
from assess import ROOT,read,write,digest,FAMILIES,metrics
from replicate_hybrid import lock_json
from run_study import train as launch
from run_gap import Stage,fresh
import paired_train as alg
import neutral_train as base
import fair_shared as env
OUT=ROOT/'stable-study'
ARM='fair-stable'
OLD=base.SKILLS
SEEDS=(301,302,303,401,402,403)
old_merit=alg.merit
old_call=env.llm
old_exec=env.execute
def check():
    if shutil.disk_usage(ROOT).free <= 40*2**30 or (ROOT/'wiki-study/resources/finished').exists():
        raise RuntimeError('Paused for disk or stop marker')
def guarded(*args,**kw):
    check()
    return old_exec(*args,**kw)
def model(tag,prompt,system='Return only the requested response.',**params):
    check()
    if not tag.startswith(ARM+'/'):
        return old_call(tag,prompt,system=system,**params)
    key=tag.replace(ARM+'/',OLD+'/',1)
    seed=int(env.digest(key)[:7],16)
    if tag.endswith('/propose'):
        r=read(ROOT/'calls'/(key+'.json'))
        payload=r['request']
        assert payload['seed']==seed and payload['model']==env.MODEL
        assert all(payload[k]==v for k,v in params.items())
        if payload['messages']==[{'role':'system','content':system},{'role':'user','content':prompt}]:
            return env.strip_fence(r['completion']['choices'][0]['message'].get('content') or '')
    return old_call(tag,prompt,system=system,seed=seed,**params)
def resolved(tag,text):
    key=tag.replace(ARM+'/',OLD+'/',1)
    r=read(ROOT/'records'/(key+'.json'))
    assert r['tag']==key and r['signature']==env.digest([key,r['skill'],'sequential'])
    return key if r['skill']==text else tag
class Matched:
    CASES=env.CASES
    llm=staticmethod(model)
    @staticmethod
    def evaluate(tag,text):
        return env.evaluate(resolved(tag,text),text)
@lru_cache(None)
def arrays(tags,text):
    pair=[read(ROOT/'records'/(resolved(t,text)+'.json')) for t in tags]
    assert all(r['skill']==text for r in pair)
    a=np.asarray([r['design']+r['selection'] for r in pair],float)
    assert a.shape==(2,120) and np.isfinite(a).all()
    return a
def swapped(a):
    n=a.shape[0]
    choices=np.asarray(list(product((0,1),repeat=n)))
    show=a[np.arange(n),choices]
    other=a[np.arange(n),1-choices]
    winners=show>=show.max(axis=1,keepdims=True)-1e-9
    scores=(winners*other).sum(1)/winners.sum(1)
    return float((scores[:,:84].mean()+scores[:,84:].mean())/2)
def teamdata(team):
    return np.stack([arrays(tuple(m['tags']),m['skill']) for m in team])
def merit(team):
    return (old_merit(team)+swapped(teamdata(team)))/2
def key(team):
    n=int((teamdata(team)[:,:,:84]==env.INVALID).any(axis=(1,2)).sum())
    return -n,merit(team),fmean(m['individual'] for m in team)
def choose(pool):
    u={}
    for m in pool:u.setdefault(m['skill'],m)
    return max(combinations(u.values(),min(3,len(u))),key=key)
def sanity():
    z=np.zeros((3,2,120))
    z[0]=1
    assert swapped(z)==1
    z[1,0]=5;z[1,1]=-5
    assert swapped(z)==-2
    z[1,0]=1;z[1,1]=-5
    assert swapped(z)==-.5
    for seed in SEEDS:
        obj=read(ROOT/'neutral-skills'/f'seed-{seed}'/'state.json')
        previous=[];decisions=[]
        for i,row in enumerate(obj['rounds']):
            pool=previous+obj['members'][3*i:3*i+3]
            original=list(alg.choose(pool))
            assert [m['id'] for m in original]==row['retained']
            alt=choose(pool)
            decisions.append(dict(original=row['retained'],new=[m['id'] for m in alt],before=key(original),after=key(alt)))
            previous=original
        print(seed,'times one-step choice changes on old pools',sum(t['original']!=t['new'] for t in decisions),'of 5',decisions[-1])
def lock():
    check()
    items=['stable_choice.py','stable-study/protocol.md','fair_shared.py','paired_train.py','neutral_train.py','neutral-study/locked.json','instances.json']
    items+=[f'neutral-skills/seed-{s}/state.json' for s in SEEDS]
    plan=dict(seeds=list(SEEDS),sha256={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in items})
    lock_json(OUT/'locked.json',plan)
    return plan
def train(seed):
    assert seed in SEEDS
    lock()
    with patch.object(alg,'choose',choose),patch.object(alg,'merit',merit),patch.object(env,'llm',model),patch.object(env,'execute',guarded):
        alg.train(Matched,seed,OUT/f'seed-{seed}',arm=ARM,common=base.COMMON,starters=base.initial(),author=base.propose)
class S(Stage):
    @property
    def out(self):return OUT/self.name
def freeze(b,plan):
    st=S('cohort-'+str(b),tuple(range(b,b+3)),36,3,40,'','fair-neutral-readout',('stable',))
    orig=ROOT/'neutral-study'/st.name
    panel=read(orig/'instances.json')
    assert digest(panel)==read(orig/'plan.json')['panel_sha']
    lock_json(st.out/'instances.json',panel)
    doc={}
    for seed in st.seeds:
        old=read(orig/'frozen.json')['docs']['skills'][str(seed)]
        folder=OUT/f'seed-{seed}'
        state=read(folder/'state.json')
        final=read(folder/'final.json')['docs']
        assert len(state['history'])==36 and len(state['members'])==18 and len(final)==3
        assert [m['skill'] for m in state['members'][:3]]==base.initial()
        team=[]
        for i,row in enumerate(state['rounds']):
            team=list(choose(team+state['members'][3*i:3*i+3]))
            assert [m['id'] for m in team]==row['retained']
        assert final==team
        chosen=[m['skill'] for m in final]
        fill=iter(t for t in chosen if t not in old)
        doc[str(seed)]=[t if t in chosen else next(fill) for t in old]
        assert set(doc[str(seed)])==set(chosen)
    plan=dict(lock=digest(plan),panel_sha=digest(panel))
    frozen=dict(plan=plan,docs={'stable':doc},signature=digest([plan,doc]))
    lock_json(st.out/'frozen.json',frozen)
    return st,frozen
def run():
    plan=lock()
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(launch,[(f'stable-{k}',['-B','stable_choice.py','seed',str(k)]) for k in SEEDS]))
    groups=[freeze(b,plan) for b in (301,401)]
    with patch.object(env,'llm',model),patch.object(env,'execute',guarded):
        for st,frozen in groups:
            if not (st.out/'scores.json').exists():fresh(st,frozen,2)
            r=read(st.out/'scores.json')
            assert r['signature']==frozen['signature'] and r['panel_hash']==frozen['plan']['panel_sha']
            print(st.name,'complete',flush=True)
if __name__=='__main__':
    if sys.argv[1]=='check':sanity()
    elif sys.argv[1]=='seed':train(int(sys.argv[2]))
    elif sys.argv[1]=='run':run()
