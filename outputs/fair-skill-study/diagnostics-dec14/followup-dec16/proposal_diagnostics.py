"""Exploratory checks after the six independent-proposal results were available.

No new model requests, solver executions, parameter fitting or changes to the chosen
method. The score controls repeat the checks already used for the main methods.
"""
import csv
from statistics import fmean
from collections import defaultdict
import regroup,sensitivity,scoring
from trial import HERE,CONF,metrics_abc as met
from independent_export import collect
import numpy as np

def read(name):
    with (HERE/'tables'/f'{name}.csv').open()as f:
        return list(csv.DictReader(f))

def build():
    assert regroup.__file__==str(HERE/'regroup.py')
    _,raw,pre=collect(CONF)
    all_scores=defaultdict(lambda:np.full((3,3,120),np.nan))
    for r in raw:
        i=40*met.F.index(r['problem'])
        x=all_scores[r['seed'],r['method']]
        loc=r['slot']-1,r['draw']-1,slice(i,i+40)
        assert np.isnan(x[loc]).all()
        x[loc]=[float(r[f'test_{n:02d}']) for n in range(1,41)]
    methods=('direct','independent','transfer','informed')
    for seed in CONF:
        for m,x,*_ in scoring.arrays(seed):
            if m in methods:
                assert (seed,m) not in all_scores
                all_scores[seed,m]=x
    orig={(int(r['seed']),r['method']):r for n in ('independent_seeds','confirm_seeds')for r in read(n)}
    assert len(all_scores)==24
    records=[];pairing=[];z={}
    for seed in CONF:
        for m in methods:
            x=all_scores[seed,m]
            assert x.shape==(3,3,120)and np.isfinite(x).all()
            for penalty in (-100,-25):
                y=np.where(x==-100,penalty,x)
                obs=sensitivity.measure(y)
                if penalty==-100:
                    for k in ('set','fixed','gain','held_set','held_gain'):
                        assert abs(obs[k]-float(orig[seed,m][k]))<1e-8
                group=regroup.measure(y)
                for k in ('gain','fixed','set'):
                    assert abs(fmean(group[k][0])-obs[k])<1e-8
                    obs['arbitrary_'+k]=group[k].mean()
                    obs['excess_'+k]=obs[k]-obs['arbitrary_'+k]
                records.append(dict(seed=seed,method=m,penalty=penalty,**obs))
                z[seed,m,penalty]=obs
    assert len(records)==48
    def matrix(m):
        return np.stack([all_scores[s,m].mean(1).reshape(3,3,40)for s in CONF])
    for a,b in (('independent','informed'),('independent','transfer'),('independent','direct')):
        bounds=met.crossed(matrix(a),matrix(b),seed=11602)
        for p in (-100,-25):
            for k in z[CONF[0],a,p]:
                y=np.asarray([z[s,a,p][k]-z[s,b,p][k]for s in CONF])
                loo=(y.sum()-y)/(len(y)-1)
                lo,hi=bounds.get(k,('','')) if p==-100 else ('','')
                pairing.append(dict(first=a,second=b,metric=k,penalty=p,**met.paired(y),
                    omit_low=loo.min(),omit_high=loo.max(),boot_low=lo,boot_high=hi))
    names={k for r in pairing for k in r}
    assert len(names)==len(pairing[0])
    scoring.out('independent_robustness',records)
    scoring.out('independent_contrasts',pairing)
    scoring.out('independent_retrieval',pre)
    for m in methods:
        vals=[z[s,m,-100]for s in CONF]
        print(m,*[f'{k} {fmean(v[k]for v in vals):.3f}'for k in
                  ('gain','within','held_within','arbitrary_gain','excess_gain')])
    for r in pairing:
        if r['penalty']==-100 and r['second']=='informed' and r['metric'] in ('set','gain','held_gain','within','excess_gain'):
            print(r['metric'],r['wins'],*[round(r[k],3)if r[k]!='' else '-' for k in
                  ('mean','lo','hi','omit_low','omit_high','boot_low','boot_high')])
    print('Exploratory training-only choice',*[round(fmean(r[k]for r in pre),4)for k in ('family','near')])

if __name__=='__main__':build()
