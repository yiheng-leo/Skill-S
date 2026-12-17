"""Independent recalculation from raw preview scores and all paired draws."""
from pathlib import Path
from statistics import fmean
import json,math
ROOT=Path(__file__).resolve().parent/'preview36'
def read(p):return json.loads(p.read_text())
def tied(see,give):
    return fmean(u for v,u in zip(see,give)if max(see)-v<=1e-9)
def close(a,b):assert math.isclose(a,b,rel_tol=1.e-9,abs_tol=1.e-8),(a,b)
def verify(a):
    p=ROOT/a
    freeze=read(p/'freeze.json');recs=read(p/'readout.json')['results'];stats=read(p/'results.json')
    assert set(freeze['jobs'])==set(recs)
    for side in ('set','opt'):
        refs=freeze['refs'][side]
        assert len(refs)==3 and len(set(sum(refs,[])))==9
        c=stats['training'][side]
        assert c['opportunities']==36 and c['inner_calls']==40*c['actual'] and c['actual']<=36
        assert stats['test'][side]['test_calls']==360
        for invalid in (-100,0):
            out=stats['scores'][side][str(invalid)]
            for k,f in enumerate(('tsp','cvrp')):
                def get(i,j,m):
                    val=recs[refs[i][j]]['results'][f]['scores'][m]
                    return invalid if val==-100 else val
                vals=[[fmean(get(i,j,m)for j in range(3))for m in range(40)]for i in range(3)]
                fixed=max(map(fmean,vals))
                best=fmean(max(x)for x in zip(*vals))
                blind=tied([fmean(x for t in row for x in recs[t]['selection'][k::2])for row in refs],list(map(fmean,vals)))
                new=[];old=[]
                for j in range(3):
                    target=[[get(i,j,m)for m in range(40)]for i in range(3)]
                    train=[[fmean(get(i,z,m)for z in range(3)if z!=j)for m in range(40)]for i in range(3)]
                    new.append(fmean(tied(tr,ts)for tr,ts in zip(zip(*train),zip(*target))))
                    old.append(tied(list(map(fmean,train)),list(map(fmean,target))))
                for name,expected in dict(fixed=fixed,set=best,gain=best-fixed,blind=blind,held_set=fmean(new),
                            held_fixed=fmean(old),held_gain=fmean(new)-fmean(old)).items():close(out[f][name],expected)
            for name in ['set','fixed','gain','blind','held_set','held_gain']:
                close(out['all'][name],(out['tsp'][name]+out['cvrp'][name])/2)
    print(a,'passed independent checks')
if __name__=='__main__':
    for a in ('simple','detailed'):verify(a)
