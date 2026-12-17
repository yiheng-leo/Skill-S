"""Capture one real trace as an illustration. Replay only the first design TSP case."""
from inner import env,health,read,D,save
import math
def run():
    z=read(D/'pilot/91403/A-strict/tsp.json')
    case=env.CASES['design'][0]
    assert case['id']=='design-tsp-01'
    coords=case['coordinates']
    ref=env.REFS['design'][0]
    saved={}
    for h in (16,20):
        seq=[]
        original=env.evaluation.replay_cost
        def record(c,actions):
            seq.extend(actions)
            return original(c,actions)
        health()
        try:
            env.evaluation.replay_cost=record
            r=env.execute(z[h-1]['source'],[case])[0]
        finally:env.evaluation.replay_cost=original
        path=[0,*seq,0]
        length=sum(math.dist(coords[p],coords[q])for p,q in zip(path,path[1:]))
        score=100*(ref/length-1)
        assert sorted(path[:-1])==list(range(len(coords)))
        assert abs(length-r['cost'])<1.e-8
        assert abs(score-z[h-1]['design'][0])<1.e-8
        saved[f'h{h}']=dict(path=path,length=length,score=score)
    item=dict(coords=coords,case=case['id'],reference=ref,**saved)
    print(case['id'],ref,saved)
    save(D/'inner-map.json',item)
if __name__=='__main__':run()
