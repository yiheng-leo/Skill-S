"""Compare the exact code kept at evaluation 36 to independent implementations.
Read existing scores only. This diagnostic does not feed training or method selection.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):os.environ[key]='1'
from itertools import product,combinations
from statistics import fmean
from hashlib import sha256
import csv,sys
import trial as t
import blind,scoring
from trial import c,env,HERE,read,home,metrics_abc as met
import numpy as np

def table(name):
    with (HERE/'tables'/(name+'.csv')).open()as f:return list(csv.DictReader(f))
def score(a,n):
    # Average n implementations per slot for each possible trio, then
    # take the winning slot on each of the same 36 selection cases.
    assert a.shape[0]==3 and a.shape[2:]==(3,12)
    group=np.array(list(combinations(range(a.shape[1]),n)))
    means=a[:,group].mean(2)
    idx=np.array(list(product(range(len(group)),repeat=3)))
    all_scores=met.best(means[np.arange(3),idx])
    return {k:float(v.mean())for k,v in all_scores.items()}
def run(stage):
    assert stage in ('dev','confirm')
    d=stage=='dev'
    methods=('set','opt','rewrite','prior','transfer')if d else ('set','informed',read(HERE/'choice.json')['method'])
    sids=t.DEV if d else t.CONF
    target={(int(u['seed']),u['method']):u for u in table(stage+'_trajectory') if int(u['budget'])==36}
    rows=[];saved=[];means=[]
    for s in sids:
        learned=read(home(s)/'frozen.json')['docs']
        refs=read(home(s)/'end.json')['refs']
        for m in methods:
            n=1 if m in ('opt','informed')else 2
            docs=learned[m]
            v=met.grouped(blind.archive_scores(s,m,docs,t)[:,:n])
            assert v.shape==(3,n,3,12)
            fresh=[]
            for i,ids in enumerate(refs[m]):
                programs=[]
                for key in ids:
                    r=read(t.record(s,key))
                    assert r['skill']==docs[i]and r['tag']==key
                    programs.append(r['selection'])
                fresh.append(programs)
                for j in range(n):
                    for k,family in enumerate(met.F):
                        saved.append(dict(seed=s,method=m,problem=family,slot=i+1,draw=j+1,
                            skill_sha=sha256(docs[i].encode()).hexdigest(),
                            **{f'val_{q+1:02d}':float(x)for q,x in enumerate(v[i,j,k])}))
            u=met.grouped(fresh)
            assert u.shape==(3,3,3,12)
            before=score(v,n);after=score(u,n)
            single=score(v,1);new=score(u,1)
            data=dict(seed=s,method=m,n=n)
            for k in ('set','fixed','gain'):
                assert abs(before[k]-float(target[s,m][k]))<1e-7
                for name,x in [('saved',before),('fresh',after),('saved_one',single),('fresh_one',new)]:
                    data[name+'_'+k]=x[k]
                data['shift_'+k]=after[k]-before[k]
                data['shift_one_'+k]=new[k]-single[k]
            assert data['fresh_set']<=data['fresh_one_set']+1e-8 and data['saved_set']<=data['saved_one_set']+1e-8
            rows.append(data)
    for m in methods:
        block=[r for r in rows if r['method']==m]
        assert len(block)==len(sids)
        z={k:fmean(x[k] for x in block) for k in block[0] if k not in ('seed','method','n')}
        means.append(dict(method=m,n=block[0]['n'],**z,drops=sum(x['shift_set']< -1e-8 for x in block)))
        print(stage,m,'same number',round(z['saved_set'],3),'->',round(z['fresh_set'],3),
              'one program each',round(z['saved_one_set'],3),'->',round(z['fresh_one_set'],3))
    for name,x in zip(('saved','seeds','summary'),(saved,rows,means)):scoring.out(stage+'_rewrite_'+name,x)
if __name__=='__main__':run(sys.argv[1])
