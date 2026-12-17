"""Training-only routes. No test outcomes are read by this file."""
from common import *
import math
from statistics import pstdev,stdev
from functools import lru_cache
def features(row):
    if row['family']=='bp':return [row['items'][0]/row['capacity']]
    xy=row['coordinates'];n=len(xy)
    ds=[sorted(math.dist(p,q) for j,q in enumerate(xy) if i!=j) for i,p in enumerate(xy)]
    near=[d[0] for d in ds]
    ds0=ds[0];dall=[v for d in ds for v in d]
    z=[n,fmean(near)*math.sqrt(n),pstdev(near)*math.sqrt(n),fmean(dall),pstdev(dall),fmean(ds0),pstdev(ds0),max(ds0)]
    if row['family']=='cvrp':
        demand=[v/row['capacity'] for v in row['demands'][1:]]
        z+=[row['capacity'],fmean(demand),pstdev(demand),max(demand)]
    return z
def vectors(arm,s):
    texts=bundle(arm,s);arr=[]
    for j,text in enumerate(texts):
        if arm=='joint':
            key=read(BASE/'frozen.json')['teams'][str(s)]['ids']['joint'][j]
            cohort=[r for r in read(BASE/f'history/{s}/joint/g5.json')['members'] if r['id']==key]
            docs=[read(ROOT/'records'/(k+'.json'))for k in cohort[0]['tags']]
        elif arm=='native':
            docs=[read(ROOT/f'confirm-study/seed-{s}/chain-{j}/final.json')]
        else:
            log=read(HERE/'train'/arm/str(s)/str(j)/'final.json')['log']
            docs=[read(ROOT/'records'/(e['tag']+'.json'))for e in log if e.get('sha')==digest(text)]
        assert docs and all(q['skill']==text for q in docs)
        arr.append([fmean(col) for col in zip(*(r['design']+r['selection'] for r in docs))])
    return list(zip(*arr))
def best(row,back=None):return max(range(3),key=lambda j:(row[j],0 if back is None else back[j],-j))
def scores(rows):return [fmean(col) for col in zip(*rows)]
def knn(x,y,t,backup):
    spreads=[max(1e-8,pstdev(v)) for v in zip(*x)]
    order=sorted(range(len(x)),key=lambda i:sum(((a-b)/d)**2 for a,b,d in zip(x[i],t,spreads)))
    return best(scores([y[i] for i in order[:5]]),backup)
def train_choose(arm,s):
    train=env.CASES['design']+env.CASES['selection']
    inputs=read(BASE/'instances.json')['cases']
    vec=vectors(arm,s)
    out={k:[]for k in ['family','local','switch']};step={}
    for j,fam in enumerate(env.FAMILIES):
        x=[features(q)for q in train[j::3]];v=vec[j::3]
        assert len(x)==len(v)==40
        prior=scores(v[:28]);fixed=best(prior)
        val=scores(v[28:]);ref=best(val)
        margins=[r[knn(x[:28],v[:28],t,prior)]-r[fixed]for t,r in zip(x[28:],v[28:])]
        prefer=fmean(margins)>stdev(margins)/math.sqrt(len(margins))+1e-9
        step[fam]=dict(mean=fmean(margins),se=stdev(margins)/math.sqrt(len(margins)),neighbor=prefer,base=ref)
        for row in inputs[40*j:40*j+40]:
            assert row['family']==fam
            local=knn(x,v,features(row),val)
            out['family'].append(ref);out['local'].append(local);out['switch'].append(local if prefer else ref)
    data=dict(routes=out,selection=step,texts=digest(bundle(arm,s)),inputhash=digest(vec))
    lock(HERE/'calibrated'/arm/f'{s}.json',data)
    return data
if __name__=='__main__':
    for a in ARMS:
        for s in SEEDS:
            if a in ('joint','native') or (HERE/'trained'/a/f'{s}.json').is_file():train_choose(a,s)

