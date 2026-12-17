"""Offline audit. Integrate finite step functions over the frozen common cost interval."""
import token_window as w
from token_window import (c,HERE,HOME,env,met,LO,HI,read,fixed,makejobs,root,np,math,sys,scoring,probe_summary,METHODS)
from itertools import pairwise

def observed(s):
    state=fixed(s)
    assert w.compute(s)==state
    refs,todo=makejobs(s,state)
    b=root(s)
    assert read(b/'done.json')==dict(seed=s,refs=refs)
    receipts=probe_summary.ledger(b)
    data={};seen=set()
    for tag,(j,doc)in todo.items():
        rec=read(b/(tag+'.json'))
        a=read(b/'cases'/(env.digest(tag)+'.json'))
        assert rec['skill']==doc and rec['tag']==tag==a['tag']
        assert env.digest(rec)==a['stamp']and rec['selection']==a['selection']
        assert len(a['scores'])==120
        keys=[]
        for family in met.F:
            for n in (1,2):
                p=f'requests/{tag}/inner/{family}/{n}.json'
                assert p in receipts and p not in seen
                r=read(b/p)['request']
                assert r['seed']==c.x.evalseed(s,w.ROLE,j,family,n)
                assert r['messages'][-1]['content']==c.inner.prompt(doc,family,rec['trials'][family][0]if n==2 else None)
                keys.append(p)
        seen.update(keys)
        data[tag]={**a,'usage':keys}
    assert seen==set(receipts)
    out=[]
    for m,path in state['menus'].items():
        for cell in path:
            g=refs[cell['name']]
            a,v=[np.array([[data[tag][k]for tag in group]for group in g])for k in ('scores','selection')]
            stats,fams=met.evaluate(a,v)
            keys=[k for group in g for tag in group for k in data[tag]['usage']]
            assert len(keys)==len(set(keys))==54
            stats.update({f+'_set':z[0]['set']for f,z in zip(met.F,fams)})
            out.append(dict(seed=s,method=m,budget=cell['budget'],train_tokens=cell['train_tokens'],draws=cell['draws'],
                            test_tokens=probe_summary.tokens(keys,receipts)['total_tokens'],**stats))
    return out,dict(seed=s,**probe_summary.tokens(receipts,receipts))
def integrate(path,above=False):
    grid=sorted({LO,HI}|{a['train_tokens']for a in path if LO<=a['train_tokens']<=HI})
    select=lambda t:w.pick(path,t,above)
    weighted=[]
    for x,y in pairwise(grid):
        point=select((x+y)/2)
        assert point['train_tokens']>=y if above else point['train_tokens']<=x
        weighted.append((point,math.log(y/x)/math.log(HI/LO),(y-x)/(HI-LO)))
    assert all(math.isclose(sum(e[i]for e in weighted),1.)for i in (1,2))
    keys=[k for k in path[0]if k not in ('seed','method')]
    for i,axis in enumerate(['log','linear'],1):
        means={key:sum(e[0][key]*e[i]for e in weighted)for key in keys}
        assert np.isclose(means['set']-means['fixed'],means['gain'])
        yield dict(axis=axis,**means)
    for level,name in [(LO,'low'),(HI,'high')]:
        point=select(level)
        yield dict(axis=name,**{key:point[key]for key in keys})
def collect(raw):
    per={}
    for r in raw:per.setdefault((r['seed'],r['method']),[]).append(r)
    metrics=[];curves=[]
    union=sorted({LO,HI}|{q['train_tokens']for q in raw if LO<=q['train_tokens']<=HI})
    for (s,m),p in sorted(per.items()):
        p=sorted(p,key=lambda a:a['budget'])
        assert all(l['train_tokens']<=r['train_tokens']for l,r in pairwise(p))
        for a in integrate(p,m=='ceiling'):
            metrics.append(dict(seed=s,method=m,**a))
        for i,x in enumerate(union):
            t=(x+union[i+1])/2 if x<HI else x
            val=w.pick(p,t,m=='ceiling')
            curves.append(dict(interval_start=x,interval_end=union[min(i+1,len(union)-1)],**val))
    # Independent quadrature on the combined cost grid, including possible duplicate checkpoints.
    for r in metrics:
        if r['axis'] not in ('log','linear'):continue
        selected=[p for p in curves if p['seed']==r['seed']and p['method']==r['method']]
        fn=math.log if r['axis']=='log'else float
        coef=np.diff([fn(x)for x in union])/(fn(HI)-fn(LO))
        for y in ('set','gain','held_gain','train_tokens'):
            assert np.isclose(coef@[p[y]for p in selected[:-1]],r[y])
    ids=sorted({r['seed']for r in metrics})
    lookup={(r['axis'],r['seed'],r['method']):r for r in metrics}
    pairs=[]
    for axis in ('log','linear','low','high'):
        for m in METHODS[1:]:
            for stat in ('set','fixed','gain','held_gain','held_set','blind','budget','train_tokens','test_tokens','tsp_set','cvrp_set','bp_set'):
                diff=[lookup[axis,s,'set'][stat]-lookup[axis,s,m][stat]for s in ids]
                pairs.append(dict(axis=axis,first='set',second=m,metric=stat,**met.paired(diff)))
    return dict(seeds=metrics,summary=list(scoring.subsets(metrics,('axis','method'))),pairs=pairs,
                curve=list(scoring.subsets(curves,('interval_start','interval_end','method'))))
def verify():
    mid=round(math.sqrt(LO*HI))
    def mk(s,m,y):
        return [dict(seed=s,method=m,budget=k,train_tokens=cost,**{n:(0. if n=='fixed' else float(pts)) for n in
        ('set','fixed','gain','held_gain','held_set','blind','test_tokens','tsp_set','cvrp_set','bp_set')})
            for k,cost,pts in [(1,LO,1),(2,mid,0),(3,mid,3),(4,HI,7)]]
    result=collect([r for s in [1,2]for m in METHODS for r in mk(s,m,1)])
    v={(r['method'],r['axis']):r['set']for r in result['summary']}
    assert np.isclose(v['set','log'],2.)and v['set','high']==7.
    assert v['ceiling','low']==1. and v['ceiling','high']==7.
    assert np.isclose(v['ceiling','log'],3.5)
    print('Separate and common-grid integrations passed, including exact ties and interval endpoints.')
def analyze():
    ids=[s for s in c.SEEDS if (root(s)/'done.json').is_file()]
    if '--final'in sys.argv:assert ids==list(c.SEEDS)
    if not ids:return print('pending')
    raw=[];paid=[]
    for s in ids:
        a,b=observed(s);raw+=a;paid.append(b)
    result=collect(raw)
    if len(ids)==len(c.SEEDS):assert sum(z['calls']for z in paid)==read(HOME/'manifest.json')['calls']
    for n,z in dict(prefixes=raw,physical=paid,**result).items():scoring.out('token_'+n,z)
    for v in result['summary']:
        if v['axis']=='log':print(v['method'],' '.join(f"{k} {v[k]:.3f}"for k in ('set','gain','held_gain','budget','train_tokens')))
    print('New readout cost',sum(p['total_tokens']for p in paid))
if __name__=='__main__':
    verify()
    if sys.argv[1:]!=['check']:analyze()

