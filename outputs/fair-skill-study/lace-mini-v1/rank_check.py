"""Secondary 2x2 on identical pools. Each cell gives design and selection 50% weight.
Two-draw robust score uses the original selector. For rank the inputs to this same
function are negated within-pool ranks over distinct skills, computed per draw.
No new model calls. This is a training-program diagnostic on fixed test inputs.
"""
from select_teams import *
from stable_choice import swapped
import analyze
from statistics import fmean as avg
def balanced(v):return .5*(v[:84].mean()+v[84:].mean())
def choose(pool,use_rank,robust):
    p=distinct(pool)
    values=prior.data(p)
    bad=(values[:,:,:84]==-100).any(axis=(1,2))
    x=-ranks(values) if use_rank else values
    def key(idx):
        a=x[list(idx)]
        low=.75*a.mean(1)+.25*a.min(1)
        primary=(balanced(low.max(0))+swapped(a))/2 if robust else balanced(a.mean(1).max(0))
        return -int(bad[list(idx)].sum()),round(float(primary),10),round(avg(balanced(t) for t in low),10)
    return [p[i] for i in max(combinations(range(len(p)),3),key=key)]
def main():
    p=read(OUT/'frozen.json')
    rows=read(OUT/'scores.json')['rows']
    data={}
    agrees=[]
    for s in SEEDS:
        old,m=base.start(s)
        c=trials(s)
        pools={'original':old+m[-3:],'full':old+list(c.values())}
        for idx in combinations(OPS,3):pools['_'.join(idx)]=old+[c[o] for o in idx]
        for label,pool in pools.items():
            q=data.setdefault(label,{}).setdefault(str(s),{})
            for rank,rob in itertools.product([0,1],repeat=2):
                team=choose(pool,rank,rob)
                if rank==0 and rob==1:agrees.append(tuple(team)==prior.choose(pool))
                arm=('rank' if rank else 'score')+('_rob' if rob else '_plain')
                q[arm]={'ids':[v['id'] for v in team],**analyze.big([[rows[t] for t in v['tags']] for v in team],range(48))}
                k=str(s)
                keys=[k+'/'+digest(v['skill'])[:24] for v in team]
                if all(t in p['jobs'] for t in keys):
                    q[arm]['redrawn']=analyze.big([[rows[t] for t in p['jobs'][j]] for j in keys],range(48))
    summary={}
    for pool,names in [('original',['original']),('full',['full']),('mix',[z for z in data if z not in ('full','original')])]:
        summary[pool]={}
        for setting in ('score_rob','rank_rob','score_plain','rank_plain'):
            allrows=[q[setting] for z in names for q in data[z].values()]
            u=[avg(data[z][str(s)][setting]['U'] for z in names) for s in SEEDS]
            ws=[avg(data[z][str(s)][setting]['within'] for z in names) for s in SEEDS]
            d=dict(U=avg(u),within=avg(ws),by_seed=u,changed=sum(q[setting]['ids']!=q['score_rob']['ids'] for z in names for q in data[z].values()),n=len(allrows))
            if all('redrawn' in v for v in allrows):
                d['fresh']=avg(v['redrawn']['U'] for v in allrows)
                d['fresh_within']=avg(v['redrawn']['within'] for v in allrows)
            summary[pool][setting]=d
            print(pool,setting,{k:round(v,5) for k,v in d.items() if k!='by_seed'})
    print('score robust vs original',sum(agrees),len(agrees))
    lock_json(OUT/'rank_sensitivity.json',dict(scores=summary,selections=data,matched=sum(agrees),total=len(agrees)))
if __name__=='__main__':main()
