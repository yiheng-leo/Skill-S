"""Exploratory grouping control on frozen outcomes. No model or evaluator calls.

Keep the first implementation column fixed. Shuffle which slots get columns 2
and 3, preserving every problem and case of a program. The six relabelings of
each column give 36 pairings, including the original. This is descriptive. It
does not simulate additional training, nor provide 36 independent replications.
"""
import os,sys
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
from itertools import permutations,product
from statistics import fmean
from collections import defaultdict
import numpy as np
import tables_abc as tab
import readout, core, metrics_abc as metrics
PERM=list(permutations(range(3)))
BASE=np.array([list(zip(PERM[0],p,q)) for p,q in product(PERM,repeat=2)])
assert BASE.shape==(36,3,3)
assert np.all(BASE[0]==np.arange(3)[:,None])

def regroup(a):
    """a[skill, repeat, problem, case]. Never shuffle maps independently."""
    assert a.shape==(3,3,3,40) and np.isfinite(a).all()
    panels=a[BASE,np.arange(3)[None,None,:],:,:]
    assert np.array_equal(panels[0],a)
    assert np.allclose(panels.sum(1),a.sum(0))
    by=metrics.best(panels.mean(2)) # permutation x family
    whole={k:v.mean(1) for k,v in by.items()}
    assert np.allclose(whole['set']-whole['fixed'],whole['gain'])
    expected=metrics.snapshot(a)
    assert all(abs(whole[k][0]-expected[k])<1e-8 for k in whole)
    return whole

def check():
    a=np.zeros((3,3,3,40))
    for j in range(3):
        a[j,:,:,j::3]=10
    v=regroup(a)
    assert np.isclose(v['set'][0],10) and v['gain'][0]>np.mean(v['gain'])
    b=np.zeros_like(a);b[0]=1
    vb=regroup(b)
    assert np.allclose(vb['gain'],0) and vb['set'][0]>vb['set'].mean()
    u=np.random.default_rng(8423).normal(size=a.shape)
    v=regroup(u)
    alt=regroup(u[:,(2,0,1)])
    assert all(np.allclose(np.sort(v[k]),np.sort(alt[k]))for k in v)
    # A collapsed slot blind to which program is used cannot create a difference.
    z=regroup(np.repeat(u[:1],3,axis=0))
    assert all(np.allclose(vec,vec[0])for vec in z.values())

def main(final):
    check()
    rows=[]; summary=defaultdict(list)
    for b,seeds in tab.ready().items():
        if final:assert list(seeds)==list(core.SEEDS)
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in tab.METHODS:
                r0=np.array([[bank[t]['scores']for t in group]for group in refs[k]]).reshape(3,3,3,40)
                failures=int((r0==-100).sum())
                for penalty in (-100,0):
                    sc=regroup(np.where(r0==-100,penalty,r0))
                    row=dict(seed=s,budget=b,method=k,penalty=penalty,distinct=len(set(plan['docs'][k])),failures=failures)
                    for key,v in sc.items():
                        row[key]=v[0]
                        row['regroup_'+key]=v.mean()
                        row['delta_'+key]=v[0]-v.mean()
                    assert abs(row['delta_gain']-row['delta_set']+row['delta_fixed'])<1e-8
                    rows.append(row)
                    if penalty==-100 and k in ('set','opt','same','start'):summary[(b,k)].append(row)
    if final:assert len(rows)==len(core.SEEDS)*len(core.BUDGETS)*len(tab.METHODS)*2
    tab.save('regroup',rows)
    for k,rr in summary.items():
        print(k,len(rr),*(round(fmean(q[t] for q in rr),3)for t in ['gain','regroup_gain','delta_gain','delta_set','delta_fixed']))
if __name__=='__main__':main('--final'in sys.argv)

