"""Read the 36-opportunity confirmation data and recover legal route traces in WASI.
These two illustrative maps were selected after viewing outcomes. They are not new observations.
"""
import core as c, readout, json, math
from types import SimpleNamespace
from pathlib import Path
from collections import defaultdict
env=c.env
def capture(instance,actions):
    cost=env.evaluation.replay_cost(instance,actions)
    return dict(cost=cost,actions=actions)
run=c.st._bind(env.execute,evaluation=SimpleNamespace(replay_cost=capture))
def trace(instance,vals):
    # Match host-forced depot returns when no customer fits. Confirm by direct sum.
    points=instance['coordinates']; demand=instance['demands']; cap=instance['capacity']
    waiting=set(range(1,len(points)))
    paths=[]
    j=0
    while waiting:
        q=cap;route=[0]
        while waiting and any(demand[v]<=q for v in waiting):
            to=vals['actions'][j];j+=1
            if not to:break
            assert to in waiting and q>=demand[to]
            waiting.remove(to);q-=demand[to];route.append(to)
        assert len(route)>1
        paths.append(route+[0])
    assert j==len(vals['actions'])
    total=sum(math.dist(points[a],points[b])for route in paths for a,b in zip(route,route[1:]))
    assert abs(total-vals['cost'])<1e-9
    return dict(total=total,routes=paths,loads=[sum(demand[h]for h in seq)for seq in paths])
def main():
    c.inner.D=c.HERE
    c.ORIGHEALTH()
    panel=c.panel()[40:80];s=91503
    frozen,refs,data=readout.retrieve(s,36)
    ids=frozen['ids']['set']
    assert ids==['s05','s12','s18']
    assert panel[9]['group']==panel[25]['group']=='tight-capacity'
    assert all(panel[i-1]['capacity']==18 and len(panel[i-1]['coordinates'])==17 for i in (10,26))
    details={}
    for i in (10,26):
        case=panel[i-1];lst=[]
        base=env.evaluation.objective(case,env.evaluation.nearest_cvrp,record=lst)
        assert base==env.evaluation.reference_cost(case)
        details[str(i)]=dict(geometry=case,reference=trace(case,dict(actions=lst,cost=base)),members=defaultdict(list))
    for slot,keys in enumerate(refs['set']):
        member=ids[slot]
        for t,tag in enumerate(keys):
            c.ORIGHEALTH()
            record=c.read(c.cached(s,tag));src=record['sources']['cvrp']
            assert record['skill']==frozen['docs']['set'][slot]
            observed=run(src,[panel[9],panel[25]])
            for caseid,new in zip([10,26],observed,strict=True):
                block=details[str(caseid)]
                row=trace(block['geometry'],new['cost'])
                actual=100*(block['reference']['total']/row['total']-1)
                assert abs(actual-data[tag]['scores'][39+caseid])<1e-8
                block['members'][member].append(dict(**row,repeat=t+1,h=record['selected']['cvrp'],score=actual,
                     source_hash=env.digest(src)))
        for k,item in details.items():
            trials=item['members'][member]
            print(k,member,'distances',[round(x['total'],4)for x in trials],'#routes',[len(x['routes'])for x in trials],
                  'loads',trials[0]['loads'],'identical routes',len(set(str(v['routes'])for v in trials))==1)
    for key,member in [('10','s18'),('26','s12')]:
        v=details[key]['members']
        assert min(r['score']for r in v[member])>max(r['score']for n in v if n!=member for r in v[n])
        assert len(set(str(r['source_hash'])for docs in v.values()for r in docs))==9
    c.write(c.HERE/'tables'/'route_example.json',dict(seed=s,ids=ids,cases=details))
if __name__=='__main__':main()

