"""Recompute the reference and match cached objectives to every readout. No generated code runs."""
from pathlib import Path
from collections import Counter
from functools import lru_cache
from math import hypot,isclose,isfinite
import os,sys
import core as c, readout, ledger, replay_abc as pr
import tables_abc as tb
def reference(v):
    family=v['family']
    if family=='bp':
        free=[]
        for x in v['items']:
            assert 0<x<=v['capacity']
            chosen=min((r,i)for i,r in enumerate(free+[v['capacity']])if r>=x)
            if chosen[1]==len(free):free.append(v['capacity'])
            free[chosen[1]]-=x
        return len(free)
    assert family in ('cvrp','tsp')
    pos=v['coordinates']
    def cost(j,k):return hypot(pos[j][0]-pos[k][0],pos[j][1]-pos[k][1])
    demand=v.get('demands',[0]*len(pos))
    cap=v.get('capacity',1)
    assert max(demand)<=cap
    todo=list(range(1,len(pos)))
    total=0;left=cap;cur=0
    while todo:
        nxt=min(((cost(cur,t),t) for t in todo if demand[t]<=left),default=None)
        if nxt is None:
            assert cur!=0
            total+=cost(cur,0)
            left,cur=cap,0
        else:
            d,cur=nxt
            total+=d;left-=demand[cur];todo.remove(cur)
    return total+cost(cur,0)

@lru_cache(None)
def panel(j):
    return c.panel(j)
@lru_cache(None)
def costs(j):
    return {r['id']:reference(r)for r in panel(j)}
def inventory():
    data=[];seen=set()
    for name,lst in [(k,c.env.CASES[k])for k in ['design','selection']]+[('confirm',panel(0)),('progress',panel(1))]:
        for i,r in enumerate(lst):
            key=c.env.digest({k:v for k,v in r.items() if k not in ('id','group','size','seed')})
            assert key not in seen
            seen.add(key)
            a=reference(r);b=c.env.evaluation.reference_cost(r)
            assert isclose(a,b,rel_tol=1e-12)
            if name in ('design','selection'):
                assert isclose(c.env.REFS[name][i],a,rel_tol=1e-12)
            family=r['family']
            n=len(r.get('items',r.get('coordinates')))-(family=='cvrp')
            data.append(dict(panel=name,case=r['id'],family=family,group=r['group'],n=n,
              capacity=r.get('capacity',''),generator_seed=r['seed'],payload_id=key,reference=round(a,10)))
    assert len(seen)==360
    tb.save('case_inventory',data)
    return len(seen)

@lru_cache(maxsize=5000)
def check_program(j,f,src):
    cases=[r for r in panel(j)if r['family']==f]
    key=c.assess.digest([src,cases,'batch8','score-v1'])
    dst=(pr.OUT if j else c.HERE/'confirmation')/'program-scores'/(key+'.json')
    rows=c.read(dst)['rows']
    assert len(rows)==len(cases)==40
    y=[];errors=[]
    for rec,case in zip(rows,cases):
        assert rec['case']==case['id']
        if 'cost'in rec:
            assert 'error' not in rec and rec['cost']>0
            if f=='bp':
                assert int(rec['cost'])==rec['cost']
                assert rec['cost']*case['capacity']>=sum(case['items'])
            z=100*(costs(j)[case['id']]/rec['cost']-1)
        else:
            z=-100
            errors.append({'case':rec['case'],'error':rec['error']})
        assert isfinite(z) and abs(rec['score']-z)<1e-8
        y.append(z)
    return key,y,errors

def check():
    inventory()
    prg=set()
    book=ledger.Book()
    fresh=set()
    for s,k,b in pr.jobs():
        for p in book.stream(s,k,b):
            for slot in p['retained']:
                prg.update((s,t)for t in slot)
    for b,seeds in tb.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            fresh.update((s,t)for t in bank)
    stats=[]
    for i,grp in enumerate((fresh,prg)):
        keys=set();n=0;missing=0;nf=0
        for s,t in sorted(grp):
            if i:
                rec=pr.lookup(s,t)
                if rec is None:
                    missing+=1;continue
            else:
                rec=c.read((c.base(s)/'scored'/(t.replace('/','_')+'.json')))
            src=tb.load(s,t)['sources']
            y=[];e=[]
            for f in c.inner.F:
                tag,v,errors=check_program(i,f,src[f])
                keys.add(tag)
                y.extend(v);e.extend(errors)
            assert len(y)==len(rec['scores'])==120 and all(abs(a-b)<1e-8 for a,b in zip(y,rec['scores']))
            assert e==rec['errors']
            n+=1;nf+=len(e)
        if '--final'in sys.argv:
            assert n>0 and not missing and all(len(z)==6 for z in tb.ready().values())
            on_disk={p.stem for p in ((pr.OUT if i else c.HERE/'confirmation')/'program-scores').glob('*.json')}
            assert keys==on_disk
        stats.append(dict(panel=['confirm','progress'][i],unique_draws=n,distinct_program_keys=len(keys),
                        checked_scores=n*120,errors=nf,pending=missing))
    tb.save('case_checks',stats)
    print('All 360 reference costs and disjoint inputs checked.',stats)
if __name__=='__main__':check()

