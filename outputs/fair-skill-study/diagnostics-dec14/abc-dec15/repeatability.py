"""Break down the cross-draw result. Logical counts are descriptive, not replications."""
import tables_abc as tb
import metrics_abc as m
import core as c, readout
from collections import defaultdict
from itertools import product
from statistics import fmean
import numpy as np

def winners(y):
    return (y>=y.max(axis=0,keepdims=True)-m.EPS)
def meanwin(a,z):
    return (a*z).sum(axis=0)/a.sum(axis=0)
def decompose(x):
    assert x.shape==(3,3,40)
    same=[];fixed_flags=[];diff=[];error=[];holdset=[];holdfix=[]
    for r in range(3):
        guide=x[:,[q for q in range(3)if q!=r]].mean(1)
        held=x[:,r]
        a=winners(guide)
        b=winners(guide.mean(axis=1))[:,None]
        held_a=meanwin(a,held)
        held_b=meanwin(b,held)
        same.append(np.all(a==b,axis=0))
        holdset.append(held_a)
        holdfix.append(held_b)
        fixed_flags.append(b.ravel())
        diff.append(held_a-held_b)
        error.append(np.any((a|b)&(held==-100),axis=0))
    z=np.asarray(diff)
    e=np.asarray(error)
    same=np.asarray(same)
    use=np.where(e,0.,z)
    vals=dict(held_set=np.mean(holdset),held_fixed=np.mean(holdfix),held_gain=z.mean(),
        help=z.clip(min=0).mean(),harm=(-z).clip(min=0).mean(),
        help_valid=use.clip(min=0).mean(),harm_valid=(-use).clip(min=0).mean(),
        held_gain_valid=use.mean(),failure_delta=np.where(e,z,0).mean(),
        n=z.size,failures=e.sum(),same=same.sum(),improved=(z>m.EPS).sum(),
        worse=(z< -m.EPS).sum(),level=(abs(z)<=m.EPS).sum())
    assert vals['n']==vals['improved']+vals['worse']+vals['level']
    assert np.allclose(vals['help']-vals['harm'],vals['held_gain'])
    assert np.allclose(vals['help_valid']-vals['harm_valid'],vals['held_gain_valid'])
    assert np.allclose(vals['held_gain_valid']+vals['failure_delta'],vals['held_gain'])
    best=winners(x)
    stable=best.all(1) & (best.sum(0)==1).all(0)[None,:]
    overall=winners(x.mean((1,2)))
    distinct=stable & ~overall[:,None]
    eligible=distinct.any(0) & (x!=-100).all((0,1)) & (z>m.EPS).all(0)
    examples=[]
    for j in np.flatnonzero(eligible):
        a=int(np.where(stable[:,j])[0][0])
        examples.append((int(j),dict(winner=a+1, fixed='|'.join(str(v+1) for v in np.flatnonzero(overall)),
              fixed_by_fold='/'.join('|'.join(str(v+1)for v in np.flatnonzero(f))for f in fixed_flags),
              benefit=z[:,j].mean(),
              **{f'delta_{r+1}':z[r,j] for r in range(3)},
              **{f'slot_{i+1}_draw_{r+1}':x[i,r,j]for i,r in product(range(3),range(3))},
              **{f'slot_{i+1}_family':x[i].mean() for i in range(3)})))
    return vals,examples
def calculate():
    allrows=[];cases=[];pool=defaultdict(list); groups=defaultdict(list)
    for b,seeds in tb.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in tb.METHODS:
                texts=plan['docs'][k]
                count=len(set(texts))
                x=np.array([[bank[t]['scores']for t in group]for group in refs[k]]).reshape(3,3,3,40)
                w=np.array([[bank[t]['selection']for t in group]for group in refs[k]])
                for pidx,prob in enumerate(m.F):
                    u=x[:,:,pidx,:]
                    v,ex=decompose(u)
                    verified=m.per_family(u,w[:,:,pidx::3])[0]
                    assert all(np.isclose(v[mn],verified[mn])for mn in ('held_set','held_fixed','held_gain'))
                    label=dict(seed=s,budget=b,method=k,problem=prob)
                    allrows.append(dict(**label,**v,similar=len(ex),eligible=len(ex) if count==3 else 0))
                    groups[b,k].append(allrows[-1])
                    for j,info in ex:
                        item=c.panel()[pidx*40+j]
                        assert item['family']==prob
                        rec=dict(**label,instance=item['id'],size=item['size'],group=item['group'],
                            distinct=count,**info,display=0)
                        cases.append(rec)
                        if count==3:pool[b,k].append(rec)
    for (b,k),group in pool.items():
        group.sort(key=lambda v:(v['benefit'],v['seed'],v['instance']))
        if b==36:group[(len(group)-1)//2]['display']=1
    result=[]
    counts=('n','failures','same','improved','worse','level','similar','eligible')
    for (b,k),group in groups.items():
        rows=[t for t in group]
        obj={q:(sum if q in counts else fmean)(r[q]for r in rows) for q in rows[0] if q not in ('seed','budget','method','problem')}
        obj=dict(budget=b,method=k,blocks=len(group)//3,**obj)
        result.append(obj)
        if k in ('set','opt','start','same'):
            print(b,k,obj['blocks'],*(round(obj[j],3)for j in ('help','harm','held_gain','held_gain_valid')),obj['similar'],obj['eligible'])
    tb.save('repeatability',allrows)
    tb.save('repeatability_summary',result)
    tb.save('repeatability_cases',cases)
def test():
    x=np.zeros((3,3,40))
    r,g=decompose(x)
    assert r['level']==120 and not g
    x[1,:,:]=2
    x[0,:,0]=3
    r,g=decompose(x)
    assert r['improved']==3 and len(g)==1 and g[0][1]['winner']==1 and r['held_gain']==.025
    x[0,0,0]=-100
    r,g=decompose(x)
    assert r['worse']==1 and not g and r['held_gain_valid']==0 and r['held_gain']<0
    assert abs(r['harm']-102/120)<1e-10
if __name__=='__main__':
    test()
    calculate()

