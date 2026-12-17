"""Exact regrouping of the 3 x 3 implementation rectangle. No new code or model requests."""
import itertools,sys
from statistics import fmean
from pathlib import Path
import trial as t
from trial import c,env,HERE,metrics_abc as met,lock
import readout,scoring
import numpy as np
perms=list(itertools.permutations(range(3)))
cube=np.asarray([[[i,p[i],q[i]]for i in range(3)]for p,q in itertools.product(perms,repeat=2)])
assert cube.shape==(36,3,3)
def measure(x):
    assert x.shape==(3,3,120)
    vals=x[cube,np.arange(3)].reshape(36,3,3,3,40)
    assert np.array_equal(vals[0].reshape(3,3,120),x)
    assert np.all(np.abs(vals.sum(1)-vals[0].sum(0))<1e-7)
    base=met.best(vals.mean(2))
    by_case=[]
    by_fam=[]
    for j in range(3):
        other=vals[:,:,[k for k in range(3)if k!=j]].mean(2)
        rest=vals[:,:,j]
        by_case.append(met.choose(other,rest,axis=1).mean(-1))
        by_fam.append(met.choose(other.mean(-1),rest.mean(-1),axis=1))
    base['held_set']=np.mean(by_case,axis=0)
    base['held_fixed']=np.mean(by_fam,axis=0)
    base['held_gain']=base['held_set']-base['held_fixed']
    for key in ('held_set','held_fixed'):
        assert np.allclose(base[key].mean(0),vals[0].mean((0,1,3)),rtol=0,atol=1e-8)
    assert np.allclose(base['held_gain'].mean(0),0,rtol=0,atol=1e-8)
    assert np.min(base['gain'])>=-1e-9
    return base
def check():
    # Independent loop over every grouping with a deliberately poor slot and failures.
    rng=np.random.default_rng(137)
    a=rng.integers(-4,6,size=(3,3,120)).astype(float)
    a[1,0,40:80]=-100
    m=measure(a)
    for b,(p,q)in enumerate(itertools.product(perms,repeat=2)):
        values=np.array([[a[i,0],a[p[i],1],a[q[i],2]]for i in range(3)])
        old,_=met.evaluate(values,np.zeros((3,3,36)))
        for k,v in m.items():assert abs(old[k]-v[b].mean())<1e-8
    perfect=np.zeros((3,3,120))
    for i in range(3):perfect[i,:,i::3]=9
    r=measure(perfect)
    assert r['gain'][0].min()>5 and r['gain'][0].mean()>r['gain'].mean()
    x=measure(np.ones_like(perfect))
    assert np.all(x['gain']==0)
    print('36 groupings passed independent paired implementation, tie and failure tests.')
def data(stage,s,b):
    if stage=='abc':
        frozen,refs,raw=readout.retrieve(s,b)
        for m,table in refs.items():
            yield m,np.asarray([[raw[key]['scores']for key in row]for row in table])
    else:
        for m,x,_,_,_ in scoring.arrays(s):
            yield m,x
def calc(stage):
    assert stage in ('abc','confirm','dev')
    seeds={'abc':c.SEEDS,'dev':t.DEV,'confirm':t.CONF}[stage]
    budgets=c.BUDGETS if stage=='abc' else [36]
    rows=[]
    for b,s in itertools.product(budgets,seeds):
        for method,x in data(stage,s,b):
            for pen in [-100,-25]:
                v=np.where(x==-100,pen,x)
                m=measure(v)
                if pen==-100:
                    audit,_=met.evaluate(v,np.zeros((3,3,36)))
                    assert all(abs(audit[k]-w[0].mean())<1e-8 for k,w in m.items())
                for key,z in m.items():
                    for pi,f in enumerate([*met.F,'all']):
                        u=z[:,pi]if pi<3 else z.mean(-1)
                        rows.append(dict(stage=stage,budget=b,method=method,problem=f,penalty=pen,metric=key,
                            seed=s,actual=float(u[0]),arbitrary=float(u.mean()),difference=float(u[0]-u.mean()),
                            min_group=float(u.min()),max_group=float(u.max())))
    out=[]
    bins={}
    for row in rows:
        k=tuple(list(row.values())[:6])
        bins.setdefault(k,[]).append(row)
    for key,part in bins.items():
        assert len(part)==len(seeds) and sorted(i['seed']for i in part)==sorted(seeds)
        h={k:v for k,v in list(part[0].items())[:6]}
        v=met.paired([u['difference']for u in part])
        out.append(dict(**h,actual=fmean(u['actual']for u in part),arbitrary=fmean(u['arbitrary']for u in part),**v))
    scoring.out('regroup_'+stage+'_seeds',rows)
    scoring.out('regroup_'+stage+'_summary',out)
    print('verified',stage,len(rows),'measurements',len(out),'summaries')
if __name__=='__main__':
    check()
    if len(sys.argv)>1:
        t.guard()
        lock(HERE/'regroup.json',dict(main=env.digest(t.verify()),source=c.sha(HERE/'regroup.py'),plan=c.sha(HERE/'regroup.md')))
        calc(sys.argv[1])

