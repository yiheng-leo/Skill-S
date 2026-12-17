"""Compare a portfolio with repeated generation at one, two and three searches."""
from itertools import product,combinations
from common import *
from route_training import vectors,best
from summarize import done,scores
from functools import lru_cache

J=(0,1,2)
pairs=list(combinations(J,2))
def select(a,s):
    mat=vectors(a,s)[84:]
    t=[]
    for j,f in enumerate(env.FAMILIES):
        v=mat[j::3]
        assert len(v)==12
        fixed=best([fmean(col)for col in zip(*v)])
        pair=max(pairs,key=lambda ix:fmean(max(row[k]for k in ix)for row in v))
        t.append(dict(family=f,single=fixed,pair=list(pair)))
    assert [e['single']for e in t]==read(HERE/'calibrated'/a/f'{s}.json')['routes']['family'][::40]
    entry=dict(chosen=t,signature=digest(mat))
    lock(HERE/'budget_choices'/a/f'{s}.json',entry)
    return t

def evaluate(v,j,t):
    cases=range(j*40,j*40+40)
    def perf(ids):
        return fmean(max(v[m][u][i] for m,u in ids)for i in cases)
    @lru_cache(None)
    def mixed(ix):
        return fmean(perf(tuple(zip(ix,draws)))for draws in product(J,repeat=len(ix)))
    def repeated(m,k):
        return fmean(perf([(m,u)for u in ix])for ix in combinations(J,k))
    m=t['single']
    row=dict(single=repeated(m,1),two_repeat=repeated(m,2),two_mix=mixed(tuple(t['pair'])),
             two_random=fmean(map(mixed,pairs)),three_repeat=repeated(m,3),three_mix=mixed(J),
             three_equal_index=fmean(perf(tuple((k,u)for k in J))for u in J),
             three_repeat_hindsight=max(repeated(k,3)for k in J))
    assert row['three_repeat']>=row['two_repeat']-1e-8 and row['two_repeat']>=row['single']-1e-8
    assert row['three_mix']>=row['two_mix']-1e-8
    row['margin']=row['three_mix']-row['three_repeat']
    row['margin_strict']=row['three_mix']-row['three_repeat_hindsight']
    return row

def avg(z):
    z=list(z);return {k:fmean(x[k]for x in z)for k in z[0]}
def panel(arms,seeds):
    choices={(a,s):select(a,s) for a in arms for s in seeds}
    data={}
    for a in arms:
        full={}
        for s in seeds:
            v=scores(a,s)
            r={f:evaluate(v,j,choices[a,s][j]) for j,f in enumerate(env.FAMILIES)}
            r['offline']=avg([r['tsp'],r['cvrp']])
            full[str(s)]=r
        agg={f:avg(row[f] for row in full.values())for f in (*env.FAMILIES,'offline')}
        data[a]=dict(by_seed=full,means=agg)
    return data

if __name__=='__main__':
    now=done()
    data=panel(ARMS if now else ARMS[:2], now or SEEDS)
    for a,r in data.items():
        print(a, '3 searches', {k:round(x,4)for k,x in r['means']['offline'].items()})
        print('delta by seed',[(s,round(z['offline']['margin'],3),round(z['offline']['margin_strict'],3)) for s,z in r['by_seed'].items()])
    if len(now)==6:write(HERE/'budget_check.json',data)

