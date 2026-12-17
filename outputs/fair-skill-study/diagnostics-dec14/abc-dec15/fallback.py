"""Read-only counterfactual from archived design outcomes. This never changes a primary result."""
import sys
import numpy as np
import tables_abc as tab
import metrics_abc as met
from statistics import fmean
from collections import defaultdict
import core as c, readout
def decision(training):
    assert training.shape[-1]==28 and np.isfinite(training).all()
    return (training==-100).any(-1)|(training.mean(-1)<0)
def trial(s,b,k,refs,bank):
    # Decide from H1/H2 design rows only before reading any confirmation values.
    selected=[[tab.load(s,t)['design']for t in g]for g in refs]
    des=met.grouped(selected)
    mask=decision(des)
    assert mask.shape==(3,3,3)
    original=np.array([[bank[t]['scores']for t in g]for g in refs]).reshape(3,3,3,40)
    val=np.array([[bank[t]['selection']for t in g]for g in refs]).reshape(3,3,12,3)
    changed=np.where(mask[:,:,:,None],0,original)
    sel=np.where(mask[:,:,None,:],0,val)
    before,details=met.evaluate(original.reshape(3,3,120),val.reshape(3,3,36),crosscheck=False)
    after,post=met.evaluate(changed.reshape(3,3,120),sel.reshape(3,3,36),crosscheck=False)
    assert before['failures']>=after['failures']
    fields=['set','fixed','gain','blind','held_gain','held_set','failures','failed_programs']
    rows=[]
    for j,f in enumerate(met.F):
        x=original[:,:,j].mean(-1)
        r=mask[:,:,j]
        same=np.abs(x)<=met.EPS
        out=dict(seed=s,budget=b,method=k,problem=f,programs=9,replaced=int(r.sum()),
            replaced_due_to_error=int((des[:,:,j]==-100).any(-1).sum()),improved=int(((x< -met.EPS)&r).sum()),
            tied=int((same&r).sum()),hurt=int(((x>met.EPS)&r).sum()),missed=int(((x< -met.EPS)&~r).sum()))
        assert out['replaced']==out['improved']+out['tied']+out['hurt']
        assert (changed[:,:,j][r]==0).all()
        assert np.array_equal(sel[:,:,:,j][r],np.zeros((int(r.sum()),12)))
        for t in fields:
            out[t]=details[j][0][t]
            out['guarded_'+t]=post[j][0][t]
        rows.append(out)
    for t in fields:
        fn=sum if t in ('failures','failed_programs')else fmean
        assert abs(fn(r[t] for r in rows)-before[t])<1e-8
        assert abs(fn(r['guarded_'+t] for r in rows)-after[t])<1e-8
    return rows
def run():
    rows=[];totals=[]
    groups=defaultdict(list)
    for b,seeds in tab.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in tab.METHODS:
                r=trial(s,b,k,refs[k],bank)
                groups[b,k].extend(r)
                rows.extend(r)
    for (b,k),rr in groups.items():
        out=dict(budget=b,method=k,n=len(rr)//3)
        for field in rr[0]:
            if field in ('seed','budget','method','problem'):continue
            fn=fmean if field.removeprefix('guarded_')in ('set','fixed','gain','blind','held_gain','held_set')else sum
            out[field]=fn(r[field]for r in rr)
        if k in ('set','opt','start'):
            print(b,k,out['n'],'seeds',out['replaced'],'of',out['programs'],'replaced,',
                out['hurt'],'worse,',*(round(out[v],3)for v in ('set','guarded_set','gain','guarded_gain','blind','guarded_blind')))
        totals.append(out)
    if '--final'in sys.argv:
        assert len(rows)==540 and len(totals)==30
    tab.save('exploratory_fallback',rows)
    tab.save('exploratory_fallback_summary',totals)
def test():
    z=np.zeros((4,28))
    z[1].fill(80.);z[1,0]=-100.
    z[2,1]=-.01
    z[3,2]=.01
    assert np.array_equal(decision(z),[False,True,True,False])
if __name__=='__main__':test();run()

