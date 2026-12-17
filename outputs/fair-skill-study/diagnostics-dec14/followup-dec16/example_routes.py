"""Trace the worked example for the ten CVRP maps. No model requests or new training."""
import time,os,math
from types import SimpleNamespace
from pathlib import Path
from hashlib import sha256
import scoring,trial as t, switches
from trial import c,env,HERE,read,st
def routes(case,actions):
    """Add returns forced by an empty feasible list and the final return to depot."""
    distance=env.evaluation.replay_cost(case,actions)
    todo=set(range(1,len(case['coordinates'])))
    left=case['capacity']
    trip=[0]
    it=iter(actions)
    while todo:
        feasible=[k for k in todo if case['demands'][k]<=left]
        j=next(it) if feasible else 0
        assert (j in feasible or (not j and trip[-1]))
        trip.append(j)
        if j==0:left=case['capacity']
        else:
            todo.remove(j)
            left-=case['demands'][j]
    assert next(it,None)is None
    trip.append(0)
    def dist(i,j):return math.dist(case['coordinates'][i],case['coordinates'][j])
    assert abs(sum(dist(i,j)for i,j in zip(trip,trip[1:]))-distance)<1e-9
    return dict(tour=' '.join(map(str,trip)),first=trip[1],trips=trip.count(0)-1,distance=distance)
def regenerate():
    c.inner.D=HERE/'behavior'
    t.guard();t.verify()
    seed=91701
    stage=t.home(seed)
    documents=t.freeze(seed)
    active=read(stage/'end.json')
    assert active['frozen']==env.digest(documents)
    all_cases=t.panel(seed)
    cases=[v for v in all_cases if v['family']=='cvrp'and v['size']==0 and v['group']=='normal-capacity']
    assert len(cases)==10 and all(len(v['coordinates'])==17 and v['capacity']==40 for v in cases)
    entries=[]
    execute=st._bind(env.execute,evaluation=SimpleNamespace(replay_cost=routes))
    for i,block in enumerate(active['refs']['transfer'],1):
        for j,tag in enumerate(block,1):
            t.guard()
            imp=read(t.record(seed,tag))
            assert imp['skill']==documents['docs']['transfer'][i-1]
            src=imp['sources']['cvrp']
            saved=read(stage/'scored'/(tag.replace('/','_')+'.json'))
            assert saved['panel']==env.digest(all_cases) and saved['implementation']==env.digest(imp)
            received=[]
            for part in (cases[:8],cases[8:]):
                t.guard()
                received+=execute(src,part)
                time.sleep(.08)
            for case,out in zip(cases,received,strict=True):
                values=out['cost']
                ref=env.evaluation.reference_cost(case)
                actual=100*(ref/values['distance']-1)
                assert abs(actual-saved['scores'][all_cases.index(case)])<1e-8
                entries.append(dict(seed=seed,method='transfer',problem='cvrp',instance=case['id'],slot=i,draw=j,
                     draft=imp['selected']['cvrp'],reference=ref,score=actual,**values))
            print('verified program',i,j,flush=True)
    assert len(entries)==90
    scoring.out('switch_routes',entries)
if __name__=='__main__':
    os.umask(0o077)
    regenerate()
