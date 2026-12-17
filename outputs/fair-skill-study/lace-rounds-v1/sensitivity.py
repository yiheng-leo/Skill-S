"""Supplementary, post-plan robustness checks. Uses only saved scores.

Resample 6 matched seed rows and the 10 instances in each of 12 problem cells,
with replacement. Draw the same column indices for every seed and arm and
re-fit the best fixed member under each resampling. These are descriptive
sensitivity ranges on a shared panel and previously explored histories.
"""
from analyze_rounds import read, names, DIR,avg
import csv, json, itertools, math, random, statistics
REPS=10000
SEED=12132026
def main():
    import numpy as np
    p=read('frozen.json')['teams'];raw=read('scores.json')['rows'];d=read('results.json')
    q=np.array([[[[raw[t]['scores'] for t in sub] for sub in s['tags'][a]] for s in p.values()] for a in names])
    assert q.shape==(6,6,3,3,120)
    mat=q.mean(axis=3).reshape(6,6,3,3,40)
    win=mat.max(axis=2)
    rng=np.random.default_rng(SEED)
    # No flattening of 720 correlated outcomes.
    ub=[];wb=[];gb=[]
    for i in range(REPS//100):
        seeds=rng.integers(0,6,(100,6))
        idx=rng.integers(0,10,(100,3,4,10))*4+np.arange(4)[None,None,:,None]
        counts=(idx.reshape(100,3,40,1)==np.arange(40)).sum(axis=2)/40.
        arms=np.arange(6)[:,None,None]
        ix=(arms,seeds[None,:,:],np.arange(100)[None,:,None])
        scores=np.einsum('asfc,bfc->asbf',win,counts)[ix].mean(axis=3)
        m=np.einsum('asmfc,bfc->asbmf',mat,counts)[ix]
        ub.append(scores.mean(axis=-1))
        wb.append((scores-m.max(axis=3).mean(axis=3)).mean(axis=-1))
        gb.append((scores-m.mean(axis=4).max(axis=3)).mean(axis=-1))
    u,w,g=[np.concatenate(v,axis=1) for v in (ub,wb,gb)]
    assert u.shape==(6,REPS) and w.min()>=-1e-8
    by={};table=[]
    for label,c in d['contrasts'].items():
        if label.endswith('_main') or label=='interaction':continue
        x,y=map(names.index,label.split('-'))
        pairs=win[x]-win[y]
        assert abs(pairs.mean()-c['U']['diff'])<1e-8
        by[label]={}
        for k,arr in [('U',u),('within',w),('global_gain',g)]:
            v=arr[x]-arr[y]
            by[label][k]=[float(x) for x in np.quantile(v,[.025,.975])]
            table.append([label,k,c[k]['diff'],*c[k]['paired95'],*by[label][k],min(c[k]['loo']),max(c[k]['loo'])])
        by[label]['drop_one_case']=[float(x) for x in [(120*pairs.mean()-pairs.mean(axis=0).max())/119,(120*pairs.mean()-pairs.mean(axis=0).min())/119]]
        print(label,'U',round(c['U']['diff'],3),'bootstrap',[round(x,3) for x in by[label]['U']])
    (DIR/'sensitivity.json').write_text(json.dumps(dict(seed=SEED,repetitions=REPS,intervals=by),indent=1))
    with (DIR/'uncertainty.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f);out.writerow(['contrast','metric','difference','paired_t_low','paired_t_high','resampled_low','resampled_high','drop_one_seed_min','drop_one_seed_max']);out.writerows(table)
if __name__=='__main__':main()
