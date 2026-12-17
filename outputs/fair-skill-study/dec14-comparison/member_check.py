"""Leave one member out. Refit training-only policies. Never use a test score to fit or route."""
from common import *
from route_training import vectors
from summarize import done,scores
from itertools import product
from collections import Counter
from statistics import fmean

def plans(arm,s):
    data=vectors(arm,s)[84:]
    choices=[]
    for f in range(3):
        v=[fmean(col)for col in zip(*data[f::3])]
        choices.append([max((j for j in range(3)if j!=remove),key=lambda j:v[j])for remove in [None,0,1,2]])
    return choices

def classify(arm,s,choice):
    v=scores(arm,s)
    result={}
    for i,f in enumerate(env.FAMILIES):
        panel=[[fmean(row[40*i+k]for row in group)for group in v]for k in range(40)]
        imp=[]
        chosen=choice[i][0]
        for omit in range(3):
            left=[j for j in range(3)if j!=omit]
            losses=[max(row)-max(row[j]for j in left)for row in panel]
            winner_ids=[k+1 for k,b in enumerate(losses)if b>1e-9]
            new_pick=choice[i][1+omit]
            delta=[row[chosen]-row[new_pick]for row in panel]
            imp.append(dict(member=omit,unique=winner_ids,opportunity=fmean(losses),practical=fmean(delta),
                           chosen=chosen,fallback=new_pick,peak=max(losses)))
        result[f]=imp
    return result

def measure(arms,seeds):
    policy={(a,s):plans(a,s)for a,s in product(arms,seeds)}
    out={}
    for a in arms:
        rows={str(s):classify(a,s,policy[a,s]) for s in seeds}
        blocks=[m for z in rows.values()for b in z.values()for m in b]
        out[a]=dict(by_seed=rows,counts=dict(total=len(blocks),sole_win=sum(bool(m['unique'])for m in blocks),
             used_winner=sum(bool(m['unique']) and m['chosen']==m['member']for m in blocks),
             useful_if_removed=sum(m['practical']< -1e-9 for m in blocks),
             lower_after_removal=sum(m['practical']>1e-9 for m in blocks)))
    return out
if __name__=='__main__':
    all_ok=len(done())==6
    out=measure(ARMS if all_ok else ARMS[:2],SEEDS)
    print('CVRP 802',out['joint']['by_seed']['802']['cvrp'][0])
    for a,z in out.items():print(a,z['counts'])
    if all_ok:write(HERE/'member_check.json',out)

