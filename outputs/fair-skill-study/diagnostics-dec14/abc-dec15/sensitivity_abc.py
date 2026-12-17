"""Check a source of asymmetry in a training curve, without fresh calls.
Skill-S averages two saved draws per slot before taking the winner. SkillOpt has
one. For each recorded trio also show the result of taking only one draw per slot,
averaged across all possible assignments. This check never changes a survivor.
"""
import csv,sys,os
from itertools import product
from collections import Counter
from statistics import fmean
import tables_abc as tb
import core as c,ledger,replay_abc
from core import base,read
import metrics_abc as m
import numpy as np
def one(a):
    seq=np.array(list(product(range(a.shape[1]),repeat=3)))
    return m.best(a[np.arange(3),seq])
def table():
    out=[];book=ledger.Book()
    for s,k,b in replay_abc.jobs():
        for r in book.stream(s,k,b):
            tags=r['retained']
            slots=[[tb.load(s,t)for t in g]for g in tags]
            a=m.grouped([[v['selection']for v in g]for g in slots])
            per=one(a);avg=m.best(a.mean(1))
            assert all((per[key].mean(0)>=avg[key]-1e-8).all()for key in ('set','fixed'))
            trial=[m.grouped(tb.load(s,t)['selection']) for t in r['attempts']]
            if trial:trial=np.asarray(trial)
            for i,f in enumerate(m.F):
                row=dict(seed=s,method=k,horizon=b,budget=r['budget'],problem=f,
                    n_evaluated=len(trial),attempt_mean=trial[:,i].mean()if len(trial)else '',
                    fail_count=(trial[:,i]==-100).sum()if len(trial)else '',retained_members=len(tags),
                    retained_training_draws=int(np.prod(a.shape[:2])))
                for key in ['set','fixed','gain']:
                    row[key]=avg[key][i]
                    row['one_each_'+key]=float(per[key][:,i].mean())
                out.append(row)
    tb.save('training_sensitivity',out)
    print('Checked',len(out),'training families over complete checkpoints')
def failure_check():
    # Repeat the summary with *all invalid case scores preserved* but a separate penalty or a
    # reference fallback. The latter is an optimistic repair thought experiment, never the headline.
    result=[]
    for b,seeds in tb.ready().items():
        for s in seeds:
            plan,refs,bank=tb.readout.retrieve(s,b)
            for k in tb.METHODS:
                x=np.array([[bank[t]['scores']for t in g]for g in refs[k]])
                w=np.array([[bank[t]['selection']for t in g]for g in refs[k]])
                for v in (-100.,-25.,0.):
                    a=np.where(x==-100,v,x)
                    z=np.where(w==-100,v,w)
                    score,_=m.evaluate(a,z,crosscheck=False)
                    result.append(dict(seed=s,method=k,budget=b,penalty=v,
                                       **{q:score[q] for q in ('set','fixed','gain','held_set','held_gain','blind')}))
    tb.save('failure_penalties',result)
if __name__=='__main__':
    table()
    if any(tb.ready().values()):failure_check()
