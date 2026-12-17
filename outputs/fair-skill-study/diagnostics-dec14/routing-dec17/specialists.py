"""Descriptive slot diagnostics. No feedback goes to training or to the selection rule."""
from pathlib import Path
from statistics import fmean
import csv,math,json
root=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text())
def one(p,plan,seed,start,comp,method,view,q):
    frozen=load(p/'freeze.json')
    ref=frozen['refs'][view]
    vals=load(p/'readout.json')['results']
    name=['chain '+str(j+1) for j in range(3)]
    if method=='set':
        name=load(root/'runs'/str(seed)/start/'set'/f'g{q-1:03d}.json')['ids']
    for fam in ['tsp','cvrp']:
        if comp=='early':panel=[v for v in plan if v['family']==fam]
        else:panel=plan['test'][fam]
        assert len(panel)==40
        a=[[[vals[t]['results'][fam]['scores'][i]for t in triplet]for i in range(40)]for triplet in ref]
        mean=[[fmean(v)for v in slot]for slot in a]
        best=[max(z)for z in zip(*mean)]
        for j in range(3):
            other=[k for k in range(3)if k!=j]
            oc=[max(mean[k][i]for k in other)for i in range(40)]
            crit=[i for i in range(40)if min(a[j][i])>max(max(a[k][i])for k in other)+1e-9]
            unique=[i for i in range(40)if mean[j][i]>oc[i]+1e-9]
            assert set(crit)<=set(unique)
            clean=[i for i in crit if all(v!=-100 for k in range(3)for v in a[k][i])]
            yield dict(comparison=comp,start=start,seed=seed,method=method,family=fam,slot=j+1,label=name[j],
                mean=fmean(mean[j]),set_score=fmean(best),without=fmean(oc),change=fmean(best)-fmean(oc),
                unique=len(unique),all_combinations=len(crit),all_combinations_clean=len(clean),
                combination_ids=' '.join(panel[i]['id']for i in crit))
def records(first_only=False):
    plan=load(root/'preview36'/'test-panel.json')
    for start in ('simple','detailed'):
        for m in ('set','opt'):
            yield from one(root/'preview36'/start,plan,91801,start,'early',m,m,4)
    if first_only:return
    plan=load(root/'panels.json')
    for seed in (91801,91802,91803):
        for start in ('simple','detailed'):
            p=root/'runs'/str(seed)/start
            for scope,config in load(p/'freeze.json')['plans'].items():
                for m in ('set','opt'):
                    yield from one(p,plan,seed,start,scope,m,m+'-'+str(config[m]),config[m])
def early_example():
    early=list(records(True))
    point=[r for r in early if r['start']=='simple'and r['method']=='set'and r['family']=='tsp']
    assert [v['label']for v in point]==['s006','s009','s011']
    assert [v['all_combinations_clean']for v in point]==[7,10,6]
    assert abs(point[1]['mean']-(-.9026962849191881))<1.e-8
    assert round(point[1]['change'],3)==1.112
    p=root/'preview36'/'simple'
    fy=load(p/'freeze.json')['refs']['set']
    obs=load(p/'readout.json')['results']
    ids=[x['id']for x in load(p.parent/'test-panel.json')if x['family']=='tsp']
    loc=ids.index(point[1]['combination_ids'].split()[0])
    scores=[[obs[t]['results']['tsp']['scores'][loc]for t in slot]for slot in fy]
    assert min(scores[1])>max(scores[0]+scores[2])
    return point,ids[loc],scores
if __name__=='__main__':
    point,key,out=early_example()
    print(key,out)
