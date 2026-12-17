"""Secondary, training-only diagnosis of the candidate pool. Never selects paid tests.
The upper envelope uses the 36 selection outcomes themselves; it is an in-sample ceiling.
Compare the chosen score with what these same candidates could cover in hindsight.
"""
import tables_abc as tb
import core as c,candidates as gen,selection as sel
import metrics_abc as met
import numpy as np
from itertools import combinations,batched
from collections import Counter
from statistics import fmean
def keep(seq):
    seen={}
    for item in seq:seen.setdefault(item['skill'],item)
    return list(seen.values())
def zvalue(seq):
    return np.array([r['observations']for r in seq],float)[:,:,84:].mean(1)
def upper(team):
    assert team
    n=min(3,len(team))
    vals=zvalue(team)
    best=-1e9;idx=None
    valid=np.array(list(map(sel.valid,team)))
    need=min(int(valid.sum()),n)
    for chunk in batched(combinations(range(len(team)),n),512):
        a=np.asarray(chunk)
        a=a[valid[a].sum(1)>=need]
        if len(a)==0:continue
        scores=vals[a].max(1).mean(1)
        k=np.argmax(scores)
        if scores[k]>best:best=float(scores[k]);idx=a[k]
    assert idx is not None
    return [team[i]for i in idx]
def diag(s,k,b):
    data=gen.data(s,k)
    members=data['members'][:b//2]
    group=keep(members)
    active=sel.upto(data,b//2)
    pool=sel.pooled(members)['match']
    best=upper(group)
    row=dict(seed=s,method=k,budget=b,pool=len(group),valid=sum(sel.valid(m)for m in group),
        distinct_selection_outcomes=len({tuple(np.round(z,9)) for z in zvalue(group)}))
    for label,team in [('online',active),('joint',pool),('optimistic',best)]:
        y=keep(team)
        q=zvalue(y)
        z=q.max(0)
        row.update({label+'_members':' '.join(r['id']for r in y),label+'_set':float(z.mean()),
                  label+'_fixed':float(q.reshape(len(q),-1,3).mean(1).max(0).mean()),
                  label+'_invalid_docs':len(y)-sum(sel.valid(r)for r in y),label+'_merit':float(c.st._merit(y))})
    row['validity_matched']=int(row['joint_invalid_docs']==row['online_invalid_docs'])
    row['pool_minus_online']=row['joint_set']-row['online_set']
    row['optimistic_minus_pool']=row['optimistic_set']-row['joint_set']
    assert row['optimistic_minus_pool']>=-1e-8
    return row
def build():
    z=[]
    for s in c.SEEDS:
        for k in ['set','wide','random']:
            for b in c.BUDGETS:
                if not ((c.base(s)/'exports'/f'{k}-{b}.json').is_file() or k=='set' and s in c.OLD_SEEDS and b<=72):continue
                z.append(diag(s,k,b))
    tb.save('pool_diagnostic',z)
    for b in c.BUDGETS:
        common=set.intersection(*[{r['seed']for r in z if r['method']==k and r['budget']==b}for k in ['set','wide','random']])
        if not common:continue
        for k in ['set','wide','random']:
            g=[r for r in z if r['budget']==b and r['method']==k and r['seed']in common]
            print(b,len(g),k,*(round(fmean(row[x]for row in g),3)for x in ['pool','valid','online_set','joint_set','optimistic_set']))
if __name__=='__main__':build()
