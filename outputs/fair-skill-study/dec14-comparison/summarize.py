"""Offline metrics from read-only score receipts. Do not use final scores during training."""
from common import *
from blind_score import metrics
from itertools import product
from collections import Counter
from statistics import stdev
sys.path.insert(0,str(BASE))
import verify_offline as ref
from functools import lru_cache
@lru_cache(None)
def old():return read(BASE/'scores.json')['rows']
def scores(a,s):
    if a in ('native','joint'):
        return [[old()[t]['scores'] for t in z] for z in mapping(a,s)]
    mat=[]
    for j,z in enumerate(mapping(a,s)):
        rec=[]
        for d,t in enumerate(z):
            item=read(HERE/'readout'/a/str(s)/f'{j}-{d}.json')
            assert item['tag']==t
            rec.append(item['scores'])
        mat.append(rec)
    return mat
def picks(a,s):
    item=read(HERE/'choices'/a/f'{s}.json')
    assert item['texts']==digest(bundle(a,s)) and item['instances']==sha(BASE/'instances.json')
    return item['picks']
def sample(a,s):
    v=scores(a,s)
    b=metrics(v,picks(a,s))
    m=ref.metrics(v)
    assert abs(m['U']-b['overall']['oracle'])<1e-8
    assert abs(m['within']-b['overall']['oracle_vs_fixed'])<1e-8
    if a in ('native','joint'):
        stored=read(BASE/'results.json')['by_seed'][str(s)][a]
        for k in m:assert abs(m[k]-stored[k])<1e-8
    pos=[0,0,0]
    for k in range(12):
        q=read(HERE/'choices'/a/str(s)/f'b{k}.json')
        for j in q['predicted']:pos[q['order'].index(j)]+=1
    m.update({k:b['overall'][k] for k in ('routed','accuracy','random','random_accuracy','regret','correct_count','actionable_count','actionable_accuracy','single_winner_count','single_winner_accuracy')})
    m['first_position']=pos[0]/120
    m['fallback_batches']=read(HERE/'choices'/a/f'{s}.json')['retries'].count(2)
    return dict(result=m,blind={k:x for k,x in b.items() if k!='cases'})
def analyze(arms,seeds):
    v={a:{str(s):sample(a,s) for s in seeds} for a in arms}
    means={a:{k:fmean(t['result'][k] for t in v[a].values() if t['result'][k]!=None) for k in v[a][str(seeds[0])]['result']} for a in arms}
    contrasts={}
    for a in arms:
        if a=='joint':continue
        diffs={}
        for k in ('U','within','routed','redraw','fixed','accuracy'):
            x=[v['joint'][str(s)]['result'][k]-v[a][str(s)]['result'][k] for s in seeds]
            h=2.57058184*stdev(x)/6**.5 if len(x)==6 else None
            diffs[k]=dict(diff=fmean(x),vals=x,wtl=[sum(z>1e-9 for z in x),sum(abs(z)<=1e-9 for z in x),sum(z< -1e-9 for z in x)],ci=None if h is None else [fmean(x)-h,fmean(x)+h])
        contrasts[a]=diffs
    return dict(by_arm=v,means=means,vs_joint=contrasts)
def done():
    return [s for s in SEEDS if all((HERE/'readout'/a/str(s)/f'{j}-{d}.json').is_file() for a,j,d in product(['evo','trace'],range(3),range(3)))]
if __name__=='__main__':
    subset=done();data=analyze(ARMS if subset else ARMS[:2],subset or SEEDS)
    for a,d in data['means'].items():print(a,{k:round(d[k],4) for k in ['U','within','routed','accuracy','random','random_accuracy','first_position','single_winner_accuracy','fallback_batches']})
    print('New baseline runs fully scored',subset)
    if len(subset)==6:write(HERE/'results.json',data)


def routed(a,s):
    data=read(HERE/'calibrated'/a/f'{s}.json')
    assert data['texts']==digest(bundle(a,s))
    options=dict(text=picks(a,s),**data['routes'])
    return {k:{key:q for key,q in metrics(scores(a,s),p).items() if key!='cases'}for k,p in options.items()}
def routing_report(arms,seeds):
    result={}
    for a in arms:
        full={str(s):routed(a,s)for s in seeds}
        agg={}
        for k in ('text','family','local','switch'):
            nodes=[row[k]['overall'] for row in full.values()]
            one=sum(x['single_winner_count'] for x in nodes)
            win=sum(round(x['single_winner_count']*(x['single_winner_accuracy'] or 0))for x in nodes)
            agg[k]=dict(only=one,hits=win,single=win/one if one else None,
                        **{m:fmean(q[m] for q in nodes) for m in ['routed','random','oracle','regret','accuracy','fixed','random_accuracy']},
                        **{f:fmean(q[k][f]['routed'] for q in full.values()) for f in ('tsp','cvrp','bp')})
        result[a]=dict(averages=agg,by_seed=full)
    return result

