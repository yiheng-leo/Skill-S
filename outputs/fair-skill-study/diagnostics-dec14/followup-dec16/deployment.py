"""Independent offline cross-check of policies usable without knowing the best answer.
The primary follow-up reports remain untouched. See deployment.md for the frozen recipe.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
from itertools import product
from statistics import fmean
import sys, csv
import numpy as np
import scoring as sc
import blind
from trial import (HERE,CONF,read,home,panel,env,metrics_abc as met)
Q=np.asarray(list(product(range(3),repeat=3)))
R=np.arange(3)
ALIGN=(Q==Q[:,:1]).all(1)
assert Q.shape==(27,3) and ALIGN.sum()==3
def clipcase(v):
    # Never open future packing items, labels, or generation metadata to the chooser.
    keys=['family']
    if v['family']!='bp':keys+=['coordinates']
    if v['family']=='cvrp':keys+=['demands','capacity']
    return {k:v[k]for k in keys}
def decide(train,hold,val):
    assert val.shape==(3,3,12) and np.isfinite(val).all()
    train=list(map(clipcase,train))
    hold=list(map(clipcase,hold))
    fam=train[0]['family']
    assert all(t['family']==fam for t in train+hold)
    pol={k:[]for k in ('family','near')}
    for indices in Q:
        w=blind.weights(train,hold,val[R,indices])
        for k in pol:pol[k].append(w[k])
    pol={k:np.stack(v)for k,v in pol.items()}
    for v in pol.values():
        assert v.shape==(27,3,40) and np.allclose(v.sum(1),1.) and v.min()>=0
    if fam=='bp':assert np.array_equal(*pol.values())
    return pol
def score(policies,pre,fam,x):
    assert x.shape==(3,3,40) and np.isfinite(x).all()
    # Pre-write expectation, one slot chosen from information before implementation.
    precal={k:float((pre[k]*x.mean(1)).sum(0).mean()) for k in ('family','near')}
    a=x[R[None,:],Q,:]
    assert a.shape==(27,3,40)
    agg={k:(policies[k]*a).sum(1)for k in ('family','near')}
    agg['oracle']=a.max(1)
    agg['usable']=agg['oracle']if fam!='bp'else agg['family']
    assert np.all(agg['oracle']+1e-9>=np.maximum(agg['family'],agg['near']))
    if fam=='bp':
        assert np.allclose(agg['family'],agg['near'])
        assert abs(precal['family']-precal['near'])<1e-8
    diff=np.max(abs(policies['family']-policies['near']),axis=1)>met.EPS
    res={'one_'+k:v for k,v in precal.items()}
    res.update({'post_'+k:float(v.mean())for k,v in agg.items()})
    res.update({'aligned_'+k:float(v[ALIGN].mean())for k,v in agg.items()})
    res['changed_choice']=float(diff.mean())
    res['oracle_fail_rate']=float((agg['oracle']==-100).mean())
    res['near_over_family']=float((agg['near']-agg['family']).mean())
    res['oracle_over_family']=float((agg['oracle']-agg['family']).mean())
    res['usable_over_family']=float((agg['usable']-agg['family']).mean())
    return res
def run():
    methods={};byfam=[];seeds=[]
    records={(int(r['seed']),r['method']):r for r in csv.DictReader((HERE/'tables/confirm_seeds.csv').open())}
    for s in CONF:
        d=read(home(s)/'retrieval.json')['weights']
        for m,x,w,_,_ in sc.arrays(s):
            rows=[]
            for i,fam in enumerate(met.F):
                sl=slice(40*i,40*i+40)
                pre={k:np.asarray(d[m]['one_'+k])[:,sl]for k in ('family','near')}
                p=decide(env.CASES['selection'][i::3],panel(s)[sl],w[:,:,i::3])
                meas=score(p,pre,fam,x[:,:,sl])
                rows.append(meas)
                byfam.append(dict(seed=s,method=m,family=fam,**meas))
            row=dict(seed=s,method=m,**{k:fmean(z[k]for z in rows)for k in rows[0]})
            ref=records[s,m]
            assert all(np.isclose(row[k],float(ref[k]),atol=1e-8) for k in ('one_family','one_near'))
            seeds.append(row)
            methods.setdefault(m,{})[s]=row
    assert len(seeds)==6*8 and len(byfam)==3*len(seeds)
    chosen=read(HERE/'choice.json')['method']
    pairs=[]
    for a,b in [(chosen,k)for k in methods if k!=chosen]+[('match','top'),('postopt','informed')]:
        for stat in seeds[0]:
            if stat in ('method','seed'):continue
            dif=[methods[a][s][stat]-methods[b][s][stat]for s in CONF]
            pairs.append(dict(first=a,second=b,metric=stat,**met.paired(dif)))
    summary=list(sc.subsets(seeds,('method',)))
    for what,items in [('blocks',byfam),('seeds',seeds),('summary',summary),('pairs',pairs),('family',list(sc.subsets(byfam,('method','family'))))]:
        sc.out('use_'+what,items)
    print('method      pre-family   pre-near   post-family  post-near    use-three   aligned')
    for v in summary:print(v['method'].ljust(11),' '.join(f"{v[z]:10.3f}" for z in ('one_family','one_near','post_family','post_near','post_usable','aligned_usable')))
def check():
    for i,fam in enumerate(met.F):
        know=env.CASES['selection'][i::3]
        hold=panel(CONF[0])[40*i:40*i+40]
        pre={v:np.ones((3,40))/3 for v in ('family','near')}
        guesses=np.zeros((3,3,12))
        p=decide(know,hold,guesses)
        x=np.zeros((3,3,40))
        x[0,:,:20]=6
        x[1,:,20:]=9
        r=score(p,pre,fam,x)
        assert abs(r['post_family']-2.5)<1e-8 and np.isclose(r['post_oracle'],7.5)
        assert np.isclose(r['post_usable'],2.5 if i==2 else 7.5)
        guesses[1]=3
        p=decide(know,hold,guesses)
        r=score(p,pre,fam,x)
        assert np.isclose(r['post_family'],4.5) and np.isclose(r['post_near'],4.5)
        p=decide(know,hold,-guesses)
        x[:,:,0:7]=-100
        r=score(p,pre,fam,x)
        assert np.isclose(r['oracle_fail_rate'],7/40)
        x=np.zeros((3,3,40))
        x[0,0]=1;x[1,0]=1;x[2,0]=1
        r=score(p,pre,fam,x)
        assert np.isclose(r['post_oracle'],1-(2/3)**3)
        assert np.isclose(r['aligned_oracle'],1/3)
    print('Passed • ties, held-out features, 27 index combinations, all failures, paired indices, hidden streams.')
if __name__=='__main__':
    check()
    if sys.argv[1:]!=['check']:
        assert not sys.argv[1:]
        run()

