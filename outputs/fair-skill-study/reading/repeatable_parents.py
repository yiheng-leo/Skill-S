"""Count outcomes that persist across BOTH implementations. Design split only."""
from pathlib import Path
from statistics import fmean
from collections import defaultdict,Counter
import json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FAMS=('tsp','cvrp','bp')
def read(p):return json.loads(p.read_text())
def describe(arm):
    out=[]
    for seed in (301,302,303,401,402,403):
        s=read(ROOT/arm/f'seed-{seed}/state.json')
        by={m['id']:m for m in s['members']}
        for stage in (0,5):
            team=[by[t] for t in s['rounds'][stage]['retained']]
            pairs=[]
            for m in team:
                records=[]
                for tag in m['tags']:
                    if arm=='free' and m['operator']=='initial':tag=tag.replace('fair-free/','fair-neutral-skills/',1)
                    r=read(ROOT/'records'/(tag+'.json'))
                    assert r['skill']==m['skill']
                    records.append(r['design'])
                pairs.append(records)
            for j,f in enumerate(FAMS):
                c=Counter();ids=Counter()
                for i in range(j,84,3):
                    scores=[[d[i] for d in pair] for pair in pairs]
                    all_v=sum(scores,[])
                    if min(all_v)==-100:c['failure']+=1
                    if max(all_v)-min(all_v)<1e-9:c['same']+=1
                    for k,vals in enumerate(scores):
                        other=[p for l,p in enumerate(scores) if l!=k]
                        if min(vals)>max(max(p) for p in other)+1e-9:
                            ids[team[k]['id']]+=1
                            c['strict']+=1
                            if min(all_v)>-100:c['all_valid']+=1
                out.append(dict(seed=seed,family=f,stage=stage,identical=c['same'],failure=c['failure'],strict=c['strict'],strict_valid=c['all_valid'],contributors=len(ids)))
    return out
if __name__=='__main__':
    d={m:describe(m) for m in ('neutral-skills','free')}
    for a in d:
        for k in [0,5]:
            for f in FAMS:
                r=[o for o in d[a] if o['stage']==k and o['family']==f]
                print(a,k,f,*[sum(x[t] for x in r) for t in ['identical','failure','strict','strict_valid']],sum(x['contributors']>=2 for x in r))
    (HERE/'repeatable-parents.json').write_text(json.dumps(d,indent=2))
