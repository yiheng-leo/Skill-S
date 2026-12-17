"""Supplemental estimate of apparent gains from implementation noise.
Only archived confirmations of the exact starter text in independent proposals.
No calls. No model rerunning. No claim that the 6,000 partitions are replications.
"""
import os
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
import core as c,candidates as gen,metrics_abc as mt
import statistics as st,numpy as np
from collections import Counter,defaultdict
from itertools import combinations
import csv
LIMIT=36 # first 36 candidates = 72 opportunities, already complete for all seeds
DRAWS=6000
M=(1,2,3,4,5,6)
def collect(s):
    z=[];meta=[];hashes=set();ids=set();prompts=set()
    for m in gen.data(s,'random')['members'][:LIMIT]:
        if m['skill']!=c.S0:continue
        for tag,row in zip(m['cache_tags'],m['observations'],strict=True):
            p=c.cached(s,tag)
            v=c.read(p)
            assert v['tag']==tag and v['skill']==c.S0 and v['design']+v['selection']==row
            assert tag not in hashes;hashes.add(tag)
            ordinal=int(tag.split('/')[3])
            assert ordinal not in ids;ids.add(ordinal)
            for f in mt.F:
                for n in (1,2):
                    q=c.read(p.parents[4]/'requests'/tag/'inner'/f/f'{n}.json')['request']
                    assert q['seed']==c.x.evalseed(s,'train',ordinal,f,n) and q['model']==c.env.MODEL
                    assert q['messages'][-1]['content']==c.inner.prompt(c.S0,f,v['trials'][f][0] if n==2 else None)
                    if n==1:prompts.add(c.env.digest(q['messages']))
            obs=np.array(v['selection']).reshape(12,3).T
            z.append(obs)
            meta.append(dict(seed=s,draw=ordinal,original=m['id'],mean=float(obs.mean()),
                 invalid_cases=int((obs==-100).sum()),**{f:float(x.mean())for f,x in zip(mt.F,obs)}))
    assert len(prompts)==3
    return np.array(z),meta

def measure(x,rng,s,group='all'):
    steps=M if group=='all' else M[:4]
    n=len(x);assert x.shape==(n,3,12)and n>=3*(max(steps)+1)
    ind=np.argsort(rng.random((DRAWS,n)),axis=1)
    # For every partition use a fresh separate holdout implementation per slot.
    # Each receives the same set of selection cases as its peers.
    verify=x[ind[:,-3:]]
    def pick(a,y):
        winners=a>=a.max(1,keepdims=True)-mt.EPS
        return (winners*y).sum(1)/winners.sum(1)
    results=[];by=[]
    gsum=np.zeros((DRAWS,3,3,12))
    risks=np.zeros((DRAWS,3,3,12),dtype=bool)
    for k in steps:
        draw=x[ind[:,(k-1)*3:k*3]]
        gsum+=draw;risks|=(draw==-100)
        arr=gsum/k
        for family,j in [('total',slice(None)),('tsp',slice(0,1)),('cvrp',slice(1,2)),('bp',slice(2,3))]:
            a=arr[:,:,j];y=verify[:,:,j]
            setv=a.max(1).mean((1,2))
            fixed=a.mean(-1).max(1).mean(1)
            apparent=setv-fixed
            held=pick(a,y).mean((1,2))-pick(a.mean(-1),y.mean(-1)).mean(1)
            assert min(apparent)>-1e-8
            one=x[:,j].mean((1,2))
            # Exact standard deviation of the mean of a uniform subset of size k.
            exact=one.std(ddof=1)*np.sqrt(1/k-1/n)
            values=a.mean((-1,-2))[:,0]
            # Approved independent sampler, direct check of top and fixed on first 5 partitions.
            for idx,q in enumerate(a[:5]):
                assert np.isclose(setv[idx],q.max(0).mean())
                assert np.isclose(fixed[idx],q.mean(2).max(0).mean())
            row=dict(seed=s,subset=group,source=n,k=k,problem=family,mean_single=float(one.mean()),sstd=float(exact),
                     q10=float(np.quantile(values,.1)),q90=float(np.quantile(values,.9)),set=float(setv.mean()),
                     fixed=float(fixed.mean()),gain=float(apparent.mean()),held_gain=float(held.mean()),
                     any_failure=float(risks[:,:,j].reshape(DRAWS,-1).any(1).mean()),
                     gain_q10=float(np.quantile(apparent,.1)),gain_q90=float(np.quantile(apparent,.9)),
                     permutations=DRAWS)
            results.append(row)
    exact=x[np.array(list(combinations(range(n),3)))]
    true=float((exact.max(1).mean((1,2))-exact.mean(3).max(1).mean(1)).mean())
    assert abs(results[0]['gain']-true)<.06
    return results
def write(n,rows):
    d=c.HERE/'tables'/(n+'.csv')
    with d.open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader();w.writerows(rows)
def main():
    rows=[];debug=[]
    for s in c.SEEDS:
        x,d=collect(s)
        print('source',s,len(d),'with any failures',sum(v['invalid_cases']>0 for v in d))
        debug+=d;rows+=measure(x,np.random.default_rng(s+167272),s)
        clean=x[(x>-100).all((1,2))]
        rows+=measure(clean,np.random.default_rng(s+315233),s,'valid')
    assert len(debug)==186 and len(rows)==6*10*4
    summary=[]
    for group,m in [('all',k)for k in M]+[('valid',k)for k in M[:4]]:
        for fam in ('total','tsp','cvrp','bp'):
            pick=[r for r in rows if r['subset']==group and r['k']==m and r['problem']==fam]
            assert len(pick)==6
            q=dict(subset=group,k=m,problem=fam,seeds=len(pick),source=sum(v['source']for v in pick),
                  **{k:st.fmean(float(r[k])for r in pick)for k in pick[0]if k not in ('source','subset','k','problem','seed','permutations')})
            if fam=='total':print(m,'SD, set, fixed, gain, held, fail',*[round(q[k],4)for k in ('sstd','set','fixed','gain','held_gain','any_failure')])
            summary.append(q)
    write('noise_draws',debug);write('noise_by_seed',rows);write('noise_summary',summary)
if __name__=='__main__':main()
