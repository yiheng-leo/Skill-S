"""Retrospective proposed changes relative to the incumbent team on design cases."""
from collections import Counter,defaultdict
from statistics import fmean
from forward_skill import data,target,SEEDS,OUT,FAMILIES
from assess import read,write
import numpy as np
out=defaultdict(list)
for s in SEEDS:
    state=read(OUT/f'seed-{s}/set/state.json');lookup={m['id']:m for m in state['members']}
    final=state['rounds'][-1]['retained']
    for g in range(1,6):
        team=[lookup[i] for i in state['rounds'][g-1]['retained']]
        base=data(team)[:,:,:84]
        for j in range(3):
            op,i,k,_,_=target(team,g,j)
            m=state['members'][3*g+j]
            x=data([m])[0,:,:84]
            b=base[:,:,k::3]
            primary=x[:,k::3]
            both=primary.min(axis=0)>b.max(axis=(0,1))+1e-9
            valid=b.min(axis=(0,1))>-100
            same=(abs(primary-b[i])<1e-9).all()
            out[op+'-'+FAMILIES[k]].append(dict(seed=s,id=m['id'],parent=team[i]['id'],
                 same_text=m['skill']==team[i]['skill'],same_scores=bool(same),strict=int((both & valid).sum()),
                 hurt=int((primary.max(0)<b[i].min(0)-1e-9).sum()),
                 changed_other=bool((abs(x-base[i])>1e-9)[:,np.arange(84)%3!=k].any()),
                 failed=bool((x==-100).any()),retained=m['id'] in state['rounds'][g]['retained'],final=m['id'] in final))
for k,items in out.items():
    print(k,len(items),{l:sum(x[l] for x in items) for l in ['same_text','same_scores','strict','hurt','changed_other','failed','retained','final']},'at least 1 win',sum(x['strict']>0 for x in items))
write(OUT/'proposal-diagnostics.json',out)
