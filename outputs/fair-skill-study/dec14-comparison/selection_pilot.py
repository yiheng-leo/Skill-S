"""Small, offline development exercise. No test panels or provider used."""
from itertools import combinations
from pathlib import Path
import json,os,math
from statistics import fmean
ROOT=Path(os.environ.get('SKILL_S_RESULTS',Path(__file__).resolve().parent)).parent
SEEDS=[701,702,703,801,802,803]

def value(v,group):
    return [max(v[k][i]for k in group)for i in range(len(v[0]))]
def tail(v):return fmean(sorted(v)[:math.ceil(len(v)*0.2)])
def choose(x):
    assert len(x)==6 and all(len(col)==84 for col in x)
    metrics={}
    for g in combinations(range(6),3):
        w=value(x,g)
        metrics[g]=dict(fail=sum(-100 in x[j] for j in g),
         individual=fmean(fmean(x[j])for j in g),coverage=fmean(w),lower=tail(w),
         backup=fmean(fmean(value(x,h))for h in combinations(g,2)))
    out={k:max(metrics,key=lambda g:(-metrics[g]['fail'],round(metrics[g][k],10),
                      round(metrics[g]['coverage'],10) if k=='lower' else 0))for k in ('individual','coverage','backup','lower')}
    return dict(starters=(0,1,2),**out)

def one(s,fold):
    ms=json.loads((ROOT/f'lace-rounds-v1/history/{s}/joint/g5.json').read_text())['members'][:6]
    assert [m['id'] for m in ms]==[f's0{k}'for k in range(1,7)]
    def split(which,ix):
        out=[]
        for m in ms:
            d=json.loads((ROOT/'records'/(m['tags'][ix]+'.json')).read_text())
            assert d['skill']==m['skill']
            out.append(d[which])
        return out
    choices=choose(split('design',fold))
    scores=split('selection',1-fold)
    outcome={}
    for method,g in choices.items():
        w=value(scores,g)
        assert len(w)==36
        fixed=fmean(max(fmean(scores[j][i::3])for j in g)for i in range(3))
        outcome[method]=dict(selected=[ms[k]['id']for k in g],score=fmean(w),gain=fmean(w)-fixed,
                              worst=tail(w),failed=w.count(-100))
    return outcome
def report():
    raw={str(s):[one(s,i)for i in (0,1)]for s in SEEDS}
    z={}
    for k in raw['701'][0]:
        vals={s:{m:fmean(side[k][m]for side in v)for m in ('score','gain','worst','failed')}for s,v in raw.items()}
        z[k]=dict(means={m:fmean(v[m]for v in vals.values())for m in vals['701']},by_seed=vals)
    return dict(raw=raw,results=z)
if __name__=='__main__':
    r=report()
    out=ROOT/'dec14-comparison'/'selection_pilot.json'
    out.write_text(json.dumps(r,indent=1))
    for k,v in r['results'].items():
        print(k,{m:round(y,4)for m,y in v['means'].items()},[round(q['score'],3)for q in v['by_seed'].values()])

