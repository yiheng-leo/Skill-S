"""Exploratory complementarity diagnostics on the first two *completed* panels.

No model calls, training changes or access to the ongoing replication panel.
Run with the project environment (NumPy). Development routers read only the
selection vectors of the deployed documents before applying them to new cases.
"""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import numpy as np

ROOT=Path(__file__).resolve().parent
FAMILIES=('tsp','cvrp','bp')
SEEDS=(101,102,103)
NBOOT=4000


def read(p):return json.loads(p.read_text())


def canonical(t):
    return re.sub(r'<!-- SLOW_UPDATE_START -->\s*<!-- SLOW_UPDATE_END -->','',t).strip()


def selection(method,seed,frozen):
    if method=='Skill-S':
        docs=read(ROOT/'skills'/f'seed-{seed}'/'final.json')['docs']
    elif method=='SkillOpt':
        docs=[read(ROOT/'skillopt'/f'seed-{seed}'/f'chain-{i}'/'final.json') for i in range(3)]
    elif method=='Hybrid':
        chosen=read(ROOT/'hybrid'/f'seed-{seed}'/'final.json')['docs']
        docs=[read(ROOT/'records'/(d['tag']+'.json')) for d in chosen]
    else:raise ValueError(method)
    assert [canonical(d['skill']) for d in docs]==[canonical(t) for t in frozen]
    return np.asarray([d['selection'] for d in docs])


def calculate(arrays,router,indices,seeds,fam):
    """Array dimensions: method, paired training seed, slot, fresh draw, case."""
    x=arrays[:,seeds][:,:,:,:,indices]
    xbar=x.mean(axis=3)
    # A common fixed slot may differ by seed; the cross-seed mean is always last.
    oracle=xbar.max(axis=2);best_slot=xbar.mean(axis=3).argmax(axis=2)
    best=np.take_along_axis(xbar,best_slot[:,:,None,None],axis=2)[:,:,0]
    global_slots=router[:,:,0][:,seeds]
    fixed=np.take_along_axis(xbar,global_slots[:,:,None,None],axis=2)[:,:,0]
    fam_id=fam[indices]
    route_idx=router[:,seeds,1:][:,:,fam_id]
    routed=np.take_along_axis(xbar,route_idx[:,:,None,:],axis=2)[:,:,0]
    family_oracle=np.empty_like(oracle)
    for family in range(3):
        mask=fam_id==family
        slot=xbar[:,:,:,mask].mean(axis=3).argmax(axis=2)
        family_oracle[:,:,mask]=np.take_along_axis(xbar[:,:,:,mask],slot[:,:,None,None],axis=2)[:,:,0]
    cross=[]
    # Rank skills on the two other code draws, test the selected slot on the third.
    for held in range(3):
        train=np.delete(x,held,axis=3).mean(axis=3)
        ix=train.argmax(axis=2)
        cross.append(np.take_along_axis(x[:,:,:,held,:],ix[:,:,None,:],axis=2)[:,:,0])
    future=np.stack(cross).mean(axis=0)
    def avg(y):return y.mean(axis=2)
    def tail(y):return np.sort(y,axis=2)[:,:,:y.shape[-1]//5].mean(axis=2)
    stats={'oracle':avg(oracle),'hindsight_single':avg(best),'selection_single':avg(fixed),
           'family_router':avg(routed),'hindsight_family_router':avg(family_oracle),
           'gain_vs_hindsight_single':avg(oracle-best),'gain_vs_sel_single':avg(oracle-fixed),
           'gain_vs_sel_family':avg(oracle-routed),'gain_vs_best_family':avg(oracle-family_oracle),
           'cases_gain_over_half_point':avg(oracle-best>.5),
           'cases_gain_over_5_points':avg(oracle-best>5),
           'oracle_lowest_fifth':tail(oracle),'hindsight_single_lowest_fifth':tail(best),
           'oracle_tail_gain':tail(oracle)-tail(best),'selection_family_lowest_fifth':tail(routed),
           'crossdraw_selection':avg(future),'crossdraw_minus_sel_single':avg(future-fixed),
           'crossdraw_minus_sel_family':avg(future-routed)}
    return stats,{'added_to_hindsight_fixed':oracle-best,'added_to_selection_family':oracle-routed,
                  'added_to_best_family':oracle-family_oracle,'crossdraw_minus_sel_family':future-routed}


def analyze(folder):
    frozen=read(folder/'frozen.json')
    scores=read(folder/'scores.json')
    assert frozen['signature']==scores['signature']
    bank=scores['results']
    panel=read(folder/'instances.json');n=len(panel)
    methods=['Skill-S' if 'Skill-S' in bank else 'Hybrid','SkillOpt']
    fam=np.array([FAMILIES.index(c['family']) for c in panel])
    assert n==120 and [sum(fam==f) for f in range(3)]==[40]*3
    arrays=np.empty((2,3,3,3,n));routers=np.empty((2,3,4),int)
    strata=defaultdict(list)
    for k,c in enumerate(panel):strata[c['family'],c['group'],c['size']].append(k)
    for m,method in enumerate(methods):
        for j,seed in enumerate(SEEDS):
            texts=frozen['docs'][method][str(seed)]
            rows=bank[method][str(seed)]
            assert {(r['slot'],r['rep']) for r in rows}=={(i,h) for i in range(3) for h in range(1,4)} and len(rows)==9
            for r in rows:
                arrays[m,j,r['slot'],r['rep']-1,:]=r['scores']
            selection_scores=selection(method,seed,texts)
            assert selection_scores.shape==(3,36)
            routers[m,j]=[selection_scores.mean(axis=1).argmax()]+[
                selection_scores[:,f::3].mean(axis=1).argmax() for f in range(3)]
    metrics,vectors=calculate(arrays,routers,np.arange(n),np.arange(3),fam)
    rng=np.random.default_rng(4618)
    replicates=defaultdict(list)
    for _ in range(NBOOT):
        c=np.concatenate([rng.choice(ix,len(ix),replace=True) for ix in strata.values()])
        s=rng.integers(0,3,3)
        draw,_=calculate(arrays,routers,c,s,fam)
        for name,val in draw.items():
            replicates[name].append(val.mean(axis=1))
    out={}
    for name,val in metrics.items():
        sim=np.asarray(replicates[name])
        diff=sim[:,0]-sim[:,1]
        out[name]={methods[i]:float(val[i].mean()) for i in range(2)}
        out[name].update(diff=float(val[0].mean()-val[1].mean()),ci_delta=np.percentile(diff,[2.5,97.5]).tolist(),
                         seed_deltas=(val[0]-val[1]).tolist(),intervals={methods[m]:np.percentile(sim[:,m],[2.5,97.5]).tolist() for m in range(2)})
    return dict(methods=methods,summary=out,routers=routers.tolist(),cases=[c['id'] for c in panel],
                per_case={k:v.tolist() for k,v in vectors.items()},bootstrap_draws=NBOOT)


if __name__=='__main__':
    out={name:analyze(path) for name,path in [('primary',ROOT/'confirmation'),('hybrid',ROOT/'hybrid'/'confirmation')]}
    (ROOT/'complement-diagnostic.json').write_text(json.dumps(out,indent=1))
    for k,d in out.items():
        print(k)
        for n,v in d['summary'].items():
            print(n,*[round(v[x],2) for x in d['methods']+['diff']], [round(q,2) for q in v['ci_delta']])
