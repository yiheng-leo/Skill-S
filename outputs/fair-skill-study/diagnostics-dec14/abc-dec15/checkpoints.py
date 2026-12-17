"""Descriptive checks of cumulative opportunities and training-token-equivalent prefixes.
Only computed over the interval that every seed and method actually reached.
"""
from pathlib import Path
import sys,os,csv,math
from statistics import fmean,stdev
import tables_abc as tab
from core import SEEDS
import numpy as np
def data(k):
    return list(csv.DictReader((tab.DATA/(k+'.csv')).open()))
def mean_sd(values):
    return fmean(values),stdev(values)
def matched(cap,seeds,branches,store=True):
    src=data('paths')
    paths={}
    for k in branches:
        for s in seeds:
            rows=[r for r in src if int(r['seed'])==s and r['method']==k and
                  (int(r['horizon'])==cap if k=='opt'else int(r['budget'])<=cap)]
            assert [int(r['budget'])for r in rows]==list(range(6,cap+1,6))
            assert all(r['progress_set']for r in rows)
            paths[s,k]=rows
    left=max(int(x[0]['train_tokens'])for x in paths.values())
    right=min(int(x[-1]['train_tokens'])for x in paths.values())
    assert left<=right
    changes={int(r['train_tokens'])for lst in paths.values()for r in lst if left<=int(r['train_tokens'])<=right}
    checkpoints=sorted(changes|set(range((left+99999)//100000*100000,right+1,100000)))
    rows=[];ck=[]
    keys=['set','fixed','gain','tsp_set','cvrp_set','bp_set']
    for axis,grid in [('tokens',checkpoints),('opportunities',range(6,cap+1,6))]:
        for level in grid:
            for k in branches:
                records=[]
                for s in seeds:
                    lst=paths[s,k]
                    used=max((q for q in lst if int(q['train_tokens'if axis=='tokens'else 'budget'])<=level),key=lambda q:int(q['budget']))
                    records.append(used)
                z=dict(axis=axis,level=level,horizon=cap,n=len(seeds),method=k)
                for feat in ['budget','train_tokens','draws','n_texts','retained_unique','attempt_mean']:
                    values=[float(q[feat])for q in records]
                    z[feat]=fmean(values)
                    z[feat+'_range']=f'{min(values):.4g} to {max(values):.4g}'
                for split in ('selection','progress'):
                    for f in keys:
                        m=split+'_'+f
                        z[m],z[m+'_sd']=mean_sd([float(r[m])for r in records])
                rows.append(z)
                if axis=='tokens':
                    for s,r in zip(seeds,records):
                        ck.append(dict(seed=s,method=k,cap=level,used=int(r['train_tokens']),opportunities=int(r['budget']),draws=int(r['draws']),
                                       selection=float(r['selection_set']),progress=float(r['progress_set']),gain=float(r['progress_gain'])))
    if store:
        tab.save('alignment',rows)
        tab.save('matched_tokens',ck)
    return rows,left,right
def report(cap=144,seeds=SEEDS,store=True):
    rows,lo,hi=matched(cap,seeds,['set','opt'],store)
    print('Common training-token support',lo,hi)
    for r in rows:
        if (r['axis']=='tokens'and r['level']in (lo,hi)) or (r['axis']=='opportunities'and r['level']in(6,36,72,108,144)):
            print(r['axis'],r['level'],r['method'],*(round(r[k],3)for k in ('budget','selection_set','progress_set','progress_gain','train_tokens')))
if __name__=='__main__':
    if '--preview'in sys.argv:report(72,SEEDS[:3],False)
    else:report()
