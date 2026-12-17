"""Exact-budget identical-text control by transposing seed and text on a shared panel.
No new model calls. All code generation is finished before reading the relevant scores.
"""
from pathlib import Path
import json
from statistics import fmean
from itertools import product
import replication_gap as rg
np=rg.np
ROOT=rg.ROOT
def measures(x):
    # x = group, slot, case. Each cell already averages the same number of cold draws.
    unit=x.max(axis=1).mean(axis=1)
    single=x.mean(axis=-1).max(axis=1)
    group=x.reshape(3,3,3,-1).mean(axis=-1).max(axis=1).mean(axis=1)
    return dict(set=float(unit.mean()),single=float(single.mean()),gain=float((unit-single).mean()),
                within=float((unit-group).mean()),each=unit.tolist(),
                per_problem=x.max(axis=1).reshape(3,3,-1).mean(axis=(0,2)).tolist())
def report(x):
    # S = seed, L = text, D = code draw, I = case
    assert x.shape[:2]==(3,3)
    y=x.mean(axis=2)
    variants=dict(mixed=measures(y),copies=measures(y.transpose(1,0,2)))
    variants['delta']={k:variants['mixed'][k]-variants['copies'][k] for k in ['set','gain','within']}
    # Independent draw check. Match the winning slot using all OTHER draws,
    # compare to best fixed slot per problem selected on those same other draws.
    for k,grid in [('mixed',x),('copies',x.transpose(1,0,2,3))]:
        d=[]
        for g in grid:
            for block in np.split(g,3,axis=-1):
                d.append(rg.analyze(block))
        variants[k]['gain_on_new_code']=fmean(a['gain_new'] for a in d)
        variants[k]['selected_on_new_code']=fmean(a['selected_new'] for a in d)
    return variants
def dev(base):
    prior='neutral-' if base>300 else ''
    second='neutral-skills' if base>300 else 'paired'
    old=rg.read(ROOT/('neutral-study/common.json' if prior else 'starters.json'))
    a=np.zeros((3,3,2,36)); perm=[3*j+i for i in range(3) for j in range(12)]
    for j,i in product(range(3),repeat=2):
        seed=base+j
        for b,tag in enumerate([f'fair-{prior}common/{seed}/initial/{i}',f'fair-{second}/{seed}/s0{i+1}/b']):
            r=rg.read(ROOT/'records'/(tag+'.json'))
            assert r['skill']==old[i] and r['mode']=='sequential'
            a[j,i,b]=[r['selection'][ix] for ix in perm]
    return a
def test(base):
    d=ROOT/'neutral-study'/f'cohort-{base}'
    frozen=rg.read(d/'frozen.json')['docs']['initial']
    bank=rg.read(d/'scores.json')['results']['initial']
    assert all(frozen[str(s)]==rg.read(ROOT/'neutral-study/common.json') for s in range(base,base+3))
    panel=rg.read(d/'instances.json')
    assert [r['family'] for r in panel]==[f for f in rg.FAMILIES for i in range(40)]
    return np.stack([rg.transform(bank[str(s)]) for s in range(base,base+3)])
if __name__=='__main__':
    plans={}
    for b in (101,201,301,401):
        for title,fn in [('training',dev),('test',test)]:
            if title=='test' and b<300:continue
            try:arr=fn(b)
            except FileNotFoundError:continue
            v=report(arr)
            plans[f'{title}-{b}']=dict(dimensions=arr.shape,**v)
            for k in ['mixed','copies']:
                print(title,b,k,*[round(v[k][j],3) for j in ['set','gain','within','gain_on_new_code','selected_on_new_code']])
    (Path(__file__).parent/'same-skill-control.json').write_text(json.dumps(plans,indent=1))
