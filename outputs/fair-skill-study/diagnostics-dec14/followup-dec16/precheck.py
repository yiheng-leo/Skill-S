"""Secondary check. Choose one document before writing. Reject a poor program using only 28 design scores.
Combines the predeclared reference fallback with pre-write choices. No test outcome enters either decision.
"""
from statistics import fmean
import sys,scoring,trial as t,blind
import numpy as np
from trial import metrics_abc as met
def summarize():
    demos=[];seeds=[]
    for s in t.CONF:
        if not (t.home(s)/'end.json').exists():continue
        policy=t.read(t.home(s)/'retrieval.json')
        assert policy==blind.learn(t,s,t.freeze(s))
        for method,x,w,design,fee in scoring.arrays(s):
            seed=dict(seed=s,method=method)
            fail=(design==-100).any(-1)
            weak=design.mean(-1)<0
            reject=fail|weak
            assert reject.shape==(3,3,3)
            safe=np.where(reject[:,:,:,None],0.,x.reshape(3,3,3,40)).reshape(3,3,120)
            mask=reject.repeat(40,axis=2)
            stats,_=met.evaluate(safe,np.where(reject[:,:,None,:],0,w.reshape(3,3,12,3)).reshape(3,3,36))
            for k in ('set','fixed','gain','held_gain'):seed['guard_'+k]=stats[k]
            for j,h,f in np.ndindex(3,3,3):
                ds=design[j,h,f]
                demos.append(dict(seed=s,method=method,slot=j+1,draw=h+1,problem=met.F[f],disabled=int(reject[j,h,f]),**{f'd{q+1:02d}':v for q,v in enumerate(ds)}))
            for label in ['family','near']:
                weights=np.array(policy['weights'][method]['one_'+label],dtype=float)[:,None,:]
                assert weights.shape==(3,1,120)and np.allclose(weights.sum(0),1)
                def expected(v):
                    return float((v*weights).sum(0).mean())
                seed[label]=expected(x)
                seed[label+'_guard']=expected(safe)
                seed[label+'_fallback']=expected(mask)
                seed[label+'_design_error']=expected(fail.repeat(40,axis=2))
                seed[label+'_test_error']=expected(x==-100)
                seed[label+'_kept_error']=expected(safe==-100)
                assert abs(seed[label+'_guard']-seed[label]-expected(safe-x))<1e-8
                assert seed[label+'_kept_error']<=seed[label+'_test_error']+met.EPS
                assert np.allclose(safe[~mask],x[~mask])
            seeds.append(seed)
    totals=list(scoring.subsets(seeds,('method',)))
    lookup={(r['seed'],r['method']):r for r in seeds}
    deltas=[]
    for key in seeds[0]:
        if key in ('seed','method'):continue
        for other in ('informed','same','set'):
            a=[lookup[s,'transfer'][key]-lookup[s,other][key]for s in t.CONF if (s,other)in lookup]
            deltas.append(dict(first='transfer',second=other,metric=key,**met.paired(a)))
    return seeds,totals,deltas,demos
if __name__=='__main__':
    rows,summary,pairs,data=summarize()
    if '--final' in sys.argv:
        import csv
        with (t.HERE/'tables/confirm_seeds.csv').open()as h:
            old={(int(r['seed']),r['method']):r for r in csv.DictReader(h)}
        assert len(rows)==len(old)==48 and len(data)==48*27
        for r in rows:
            q=old[r['seed'],r['method']]
            for label in ['guard_set','guard_gain','guard_held_gain','family','near']:
                assert abs(r[label]-float(q[('one_' if label in ('family','near')else '')+label]))<1.e-7
        for label,x in dict(seeds=rows,summary=summary,pairs=pairs,design=data).items():scoring.out('precheck_'+label,x)
    print('Per problem, after fallback, fallback frequency, errors before and after')
    for r in summary:
        print(r['method'],*[round(r[k],3)for k in ('family','family_guard','family_fallback','family_test_error','family_kept_error')])
