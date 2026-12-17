"""Pre-test failure-handling sensitivity, retrospective for the 301/401 cohorts.
A uniform rule uses only design status, keeps all denominators, never replans based on test outcomes.
"""
from pathlib import Path
from statistics import fmean
from collections import Counter
import json,sys,os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
import numpy as np
from replication_gap import read,ROOT,HERE,analyze,transform,FAMILIES
def measure(rows):
    x=transform(rows)
    eligible=np.zeros((3,3,3),bool)
    for r in rows:
        d=read(ROOT/'records'/(r['tag']+'.json'))
        assert d['tag']==r['tag']
        for j in range(3):
            eligible[r['slot'],r['rep']-1,j]=min(d['design'][j::3])>-100
    valid=eligible.repeat(40,axis=2)
    # Sensitivity: if this particular implementation ever failed on the 28 design cases,
    # use the fixed reference instead. Zero is the reference by definition, even on ties.
    fallback=np.where(valid,x,0.)
    def points(a):
        v=[analyze(a[:,:,j*40:j*40+40]) for j in range(3)]
        return {k:fmean(w[k] for w in v) for k in ['oracle','family','oracle_gain','gain_new','selected_new','family_new']}
    return dict(original=points(x),fallback=points(fallback),design_failures=int((~eligible).sum()),test_errors=int((x==-100).sum()),
        hidden_test_errors=int(((x==-100)&valid).sum()),discarded_valid=int(((x>-100)&~valid).sum()))
def run(forward):
    results={}
    for b in ([501,601] if forward else [301,401]):
        paths=['forward-study'] if forward else ['neutral-study','free-study','stable-study']
        for p in paths:
            d=ROOT/p/f'cohort-{b}'
            for name,group in read(d/'scores.json')['results'].items():
                for s,rows in group.items():
                    results.setdefault(name,{})[s]=measure(rows)
    sums={}
    for m,by in results.items():
        assert len(by)==6
        z={k:sum(r[k] for r in by.values()) for k in ['design_failures','test_errors','hidden_test_errors','discarded_valid']}
        for rule in ('original','fallback'):
            z[rule]={k:fmean(r[rule][k] for r in by.values()) for k in next(iter(by.values()))[rule]}
        sums[m]=z
        print(m,[z[k] for k in ('design_failures','test_errors','hidden_test_errors','discarded_valid')], *[f"{z[r][k]:.3f}" for r in ('original','fallback') for k in ('oracle','oracle_gain','gain_new')])
    (HERE/('fallback-forward.json' if forward else 'fallback.json')).write_text(json.dumps(dict(seeds=results,summary=sums),indent=1))
if __name__=='__main__':run('--forward' in sys.argv)
