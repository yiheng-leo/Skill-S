"""A/B/C analysis. Pure numerical code. Last two axes of a grid are repeats, cases."""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
import numpy as np
from itertools import product
from math import sqrt
from scipy.stats import t
from statistics import fmean,stdev
F=('tsp','cvrp','bp')
EPS=1e-9
KEYS=('set','fixed','gain','held_set','held_fixed','held_gain','blind','mean_slot','strict','any_strict','failures','failed_programs','no_clean_option')
COUNTS={'strict','any_strict','failures','failed_programs','no_clean_option'}
def choose(scores,values,axis=0):
    winner=scores>=scores.max(axis=axis,keepdims=True)-EPS
    return (values*winner).sum(axis=axis)/winner.sum(axis=axis)
def grouped(v):
    # Last dimension interleaved TSP/CVRP/BP --> grouped by family.
    v=np.asarray(v,dtype=float)
    assert v.shape[-1]%3==0
    return v.reshape(*v.shape[:-1],-1,3).swapaxes(-2,-1)
def best(scores):
    """Retrospective per-instance choice vs one fixed slot per task.
    Shape [batch..., slot, family, case]. Never maximize over repeats.
    """
    a=np.asarray(scores,dtype=float)
    assert a.shape[-3:-1]==(3,3) and np.isfinite(a).all()
    best_on_map=a.max(axis=-3)
    by_case=best_on_map.mean(-1)
    by_problem=a.mean(axis=-1).max(axis=-2)
    return dict(set=by_case,fixed=by_problem,gain=by_case-by_problem)
def macro(a):
    return {k:float(np.mean(v)) for k,v in best(a).items()}
def snapshot(a):
    # Incoming vector [slot, repeat, family, case]. Supports 1- and 2-draw training paths.
    avg=a.mean(1)
    rows=best(avg)
    d={k:float(v.mean())for k,v in rows.items()}
    for k,v in rows.items():
        for i,f in enumerate(F):d[f+'_'+k]=float(v[i])
    d['invalid']=int((a==-100).sum())
    return d

def per_family(x,w):
    """x [slot, repeat, case] and w [slot, repeat, selection case]."""
    assert x.ndim==3 and x.shape[:2]==(3,3) and w.shape==(3,3,12)
    assert np.isfinite(x).all()and np.isfinite(w).all()and x.min()>=-100
    av=x.mean(1); totals=av.mean(-1)
    leaders=av.max(0)
    fixed=float(totals.max())
    family=float(choose(w.mean((1,2)),totals))
    held=[];single=[];held_vals=[]
    for r in range(3):
        y=x[:,[j for j in range(3)if j!=r]].mean(1)
        z=x[:,r]
        by=choose(y,z)
        held.append(by.mean())
        held_vals.append(by)
        single.append(choose(y.mean(1),z.mean(1)))
    invalid=x==-100
    contrib=[];strict=[];wins=[]
    for j in range(3):
        other=np.delete(av,j,axis=0).max(0)
        contrib.append(leaders-other)
        strict.append((x[j]>np.delete(x,j,axis=0).max(0)+EPS).all(0))
        wins.append(av[j]>other+EPS)
    contrib,strict,wins=[np.array(z)for z in (contrib,strict,wins)]
    assert (contrib>=-EPS).all() and (strict<=wins).all()
    assert (wins.sum(0)<=1).all()
    full=float(leaders.mean())
    result=dict(set=full,fixed=fixed,gain=full-fixed,
                held_set=fmean(held),held_fixed=fmean(single),held_gain=fmean(held)-fmean(single),
                blind=family,mean_slot=float(totals.mean()),
                strict=int(strict.sum()),any_strict=int(wins.sum()),
                failures=int(invalid.sum()),failed_programs=int(invalid.any(2).sum()),
                no_clean_option=int(invalid.any(1).all(0).sum()))
    assert result['gain']>=-1e-8 and result['blind']<=fixed+1e-8
    per=dict(value=av,best=leaders,win=wins,strict=strict,leave=contrib,
             held=np.mean(held_vals,axis=0),failed=invalid.sum(1))
    return result,per

def evaluate(x,w,crosscheck=True):
    a=np.asarray(x,dtype=float)
    w=np.asarray(w,dtype=float)
    assert a.shape==(3,3,120)and w.shape==(3,3,36)
    r=[per_family(a[:,:,40*i:40*i+40],w[:,:,i::3])for i in range(3)]
    stats={k:(sum if k in COUNTS else fmean)(rr[0][k]for rr in r)for k in KEYS}
    if crosscheck:
        import outer_summary as old
        # check every old metric with a second evaluator using Python loops
        check=old.metrics(a.tolist(),train=w.mean(1).tolist())
        for k in ('set','fixed','gain','held_set','held_fixed','held_gain','failed_programs','failures','blind','mean_slot'):
            other=check[dict(blind='train_choice',mean_slot='single_draw').get(k,k)]
            assert abs(stats[k]-other)<1e-8,(k,other,stats[k])
    d=snapshot(a.reshape(3,3,3,40))
    for k in ('set','fixed','gain'):assert abs(stats[k]-d[k])<1e-8
    return stats,r

def paired(delta):
    z=np.asarray(delta,float)
    n=len(z)
    assert n>0 and z.ndim==1 and np.isfinite(z).all()
    center=float(z.mean())
    result=dict(n=n,mean=center,median=float(np.median(z)),wins=int((z>EPS).sum()),ties=int((abs(z)<=EPS).sum()),
                losses=int((z<-EPS).sum()),minimum=float(z.min()),maximum=float(z.max()))
    if n>1:
        sd=float(z.std(ddof=1))
        radius=sd/sqrt(n)*float(t.ppf(.975,n-1))
        signs=np.asarray(list(product([-1,1],repeat=n)))
        res=(signs*z).mean(1)
        # exploratory exact paired sign-flip fraction; no multiple testing claim
        result.update(sd=sd,lo=center-radius,hi=center+radius,flip=float((abs(res)>=abs(center)-EPS).mean()))
    else:result.update(sd='',lo='',hi='',flip='')
    return result

def no_fail(x,y):
    # Complete cases are a sensitivity only. Never remove them from primary scores.
    assert x.shape==y.shape==(3,3,3,40)
    mask=((x!=-100)&(y!=-100)).all((0,1))
    effect={}
    for i,f in enumerate(F):
        keep=mask[i]
        effect[f+'_n']=int(keep.sum())
        if not keep.any():
            # Preserve an explicit missing field and a consistent table schema
            # if at least one program fails on every example of this family.
            for name in ('set','fixed','gain'):
                effect[f+'_'+name]=''
            continue
        def sep(a):
            a=a[:,:,i,:][:,:,keep].mean(1)
            return a.max(0).mean(),a.mean(1).max()
        s,fixed=np.asarray(sep(x))-np.asarray(sep(y))
        effect.update({f+'_set':s,f+'_fixed':fixed,f+'_gain':s-fixed})
    for k in ('set','fixed','gain'):
        effect[k]=fmean(effect[f+'_'+k]for f in F)if mask.any(1).all()else ''
    return effect

def crossed(a,b,iterations=10000,seed=231240):
    """Resample seeds as intact pairs and maps within every size/distribution cell.
    Input shape [seed, slot, family, case] after within-slot averaging; maps are shared.
    Two distributions and two sizes cycle every four cases. Recount fixed winners in every resample.
    """
    a,b=np.asarray(a,float),np.asarray(b,float)
    assert a.shape==b.shape and a.ndim==4 and a.shape[1:]==(3,3,40)
    n=len(a)
    rng=np.random.default_rng(seed)
    samps=[]
    for pos in range(0,iterations,64):
        m=min(64,iterations-pos)
        rows=rng.integers(n,size=(m,n))
        cells=(rng.integers(10,size=(m,3,4,10))*4+np.arange(4)[None,None,:,None]).reshape(m,3,40)
        def scores(z):
            chosen=np.take_along_axis(z[rows],cells[:,None,None,:,:],axis=-1)
            val=best(chosen)
            return np.column_stack([val[k].mean(axis=(1,2))for k in ('set','fixed','gain')])
        samps.append(scores(a)-scores(b))
    out=np.concatenate(samps,axis=0)
    assert np.allclose(out[:,2],out[:,0]-out[:,1])
    return {k:tuple(map(float,np.quantile(out[:,i],[.025,.975])))for i,k in enumerate(('set','fixed','gain'))}

def self_test():
    import core as c
    from core import read
    hold=c.panel()
    assert all(len({(hold[j+i*40]['size'],hold[j+i*40]['group'])for j in range(x,40,4)})==1 for i in range(3)for x in range(4))
    x=np.zeros((3,3,120));w=np.zeros((3,3,36))
    z,_=evaluate(x,w)
    assert z['gain']==z['set']==z['held_gain']==z['strict']==0
    x[0,:,::2]=10;x[1,:,1::2]=10
    z,sub=evaluate(x,w)
    assert z['set']==10 and z['gain']==5 and z['held_gain']==5 and z['strict']==120
    assert sub[2][1]['leave'][0].mean()==5
    y=x.copy();y[1,:,::2]=10
    val,_=evaluate(y,w)
    assert val['set']==10 and val['fixed']==10 and val['gain']==0
    x[:]=0
    for j in range(3):x[j,j,:]=12
    z,_=evaluate(x,w)
    assert abs(z['gain'])<1e-9 and z['strict']==0
    x[:]=0
    for j in range(3):x[j,:,j*40:(j+1)*40]=10
    z,_=evaluate(x,w)
    assert z['fixed']==10 and z['set']==10 and z['gain']==0
    # Each family already solved by its own member. Gain must be zero.
    v=x.reshape(3,3,3,40)
    err=v.copy();err[0,0,0,:]=-100
    assert no_fail(err,v)['set']=='' and no_fail(err,v)['tsp_gain']==''
    assert tuple(no_fail(err,v))==tuple(no_fail(v,v))
    assert all(k==(0,0) for k in crossed(np.array([v.mean(1)]*3),np.array([v.mean(1)]*3),500).values())
    assert paired([1,2,3,-1,0,2])['wins']==4
    # Recompute all 6 historic main endpoints with the original code as an independent check
    count=0
    for s in c.OLD_SEEDS:
        for method in ('set','opt'):
            q=read(c.OLD/'outer'/'scores'/f'{s}-simple-36-3-{method}.json')['rows']
            evaluate(np.array([z['scores'] for z in q]).reshape(3,3,120),np.array([z['selection']for z in q]).reshape(3,3,36))
            count+=1
    print('Metric tests passed, including',count,'old endpoints and paired synthetic checks.')
if __name__=='__main__':self_test()
