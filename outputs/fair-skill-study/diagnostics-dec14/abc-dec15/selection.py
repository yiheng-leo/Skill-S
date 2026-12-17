"""Frozen outputs and same-pool ablations. No agent, new cases or held-out scores."""
import core as c
from core import base, read, lock, write, st, env, S0
import candidates as gen
import numpy as np
from functools import lru_cache
import itertools as it
import os,sys,math
from statistics import fmean
def upto(state,n):
    assert 3<=n<=len(state['members'])
    g,extra=divmod(n,3)
    ids=state['rounds'][g-1]['ids']
    prior=[state['members'][int(i[1:])-1]for i in ids]
    if extra:
        prior=st._select(prior+state['members'][3*g:n])[0]
    return prior
def opt_history(s,b):
    hist=[read(c.optpath(s,b,j)/'history.json')for j in range(3)]
    assert all(len(ch)==b//3 for ch in hist)
    return hist
def used(s,b):
    seen=set()
    for j,chain in enumerate(opt_history(s,b)):
        keys={r['proposed_tag']for r in chain if r['proposed_tag']}
        dest=c.optpath(s,b,j)
        root=c.OLD if dest.is_relative_to(c.OLD/'outer') else base(s)
        directory=root/'ops'/f'd14-simple-opt-3-{b}'/str(s)/str(j)/'usage'
        paid={read(p)['target']for p in directory.glob('*.json')}
        assert keys==paid,(s,b,j,keys-paid,paid-keys)
        assert not (seen&keys)
        seen|=paid
    assert 6<=len(seen)<=b
    return len(seen)
def valid(m):
    return not np.any(np.array(m['observations'])[:,:84]==-100)
def per_problem(a):
    return tuple(a[:,j::3].mean() for j in range(3))
def scores_batch(a,idx):
    # Original stability-aware objective with one cross-check for every
    # possible way to split two independent searches for each text.
    z=a[idx] # trials x 3 x 2 x 120
    robust=(0.75*z.mean(2)+0.25*z.min(2)).max(1)
    total=np.zeros_like(robust)
    k=np.arange(3)
    for t in it.product((0,1),repeat=3):
        t=np.asarray(t)
        see=z[:,k,t,:]
        win=(see>=see.max(1,keepdims=True)-1e-9)
        total+=(win*z[:,k,1-t,:]).sum(1)/win.sum(1)
    q=(robust+total/8)/2
    return (q[:,:84].mean(1)+q[:,84:].mean(1))/2
def pooled(members,check=False):
    by={}
    for a in members:
        by.setdefault(a['skill'],a)
    M=list(by.values())
    if len(M)<3:
        fill=st._select(members)[0]
        return dict(match=fill,top=fill,raw=fill)
    ok=[valid(m)for m in M]
    alone=[m['individual']for m in M]
    top=sorted(range(len(M)),key=lambda i:(ok[i],alone[i]),reverse=True)[:3]
    raw=sorted(range(len(M)),key=lambda i:fmean(M[i]['selection']),reverse=True)[:3]
    nneed=sum(ok[i]for i in top)
    a=np.array([m['observations']for m in M])
    near=[]
    best=-math.inf
    for batch in it.batched((q for q in it.combinations(range(len(M)),3) if sum(ok[k]for k in q)==nneed),256):
        vals=scores_batch(a,np.array(batch))
        if check:
            for i in (0,len(batch)//2,len(batch)-1):
                assert abs(vals[i]-st._merit([M[k] for k in batch[i]]))<1e-10
        best=max(best,float(vals.max()))
        near.extend((float(vals[i]),batch[i])for i in np.flatnonzero(vals>=best-1e-10))
    close=[q for v,q in near if v>=best-1e-10]
    combo=max([[M[j]for j in q]for q in close],key=st._rank)
    assert abs(st._merit(combo)-best)<1e-10
    if check:
        expected=st._select(M)[0]
        assert [m['id']for m in expected]==[m['id']for m in combo]
    return dict(match=combo,top=[M[i]for i in top],raw=[M[i]for i in raw])
def selections(s,b,check=False):
    assert b in c.BUDGETS
    nn=b//2
    sets={k:gen.data(s,k) for k in ['set','wide','random']}
    arm={};ids={}
    for k,z in sets.items():
        snap=z['rounds'][nn//3-1]
        assert snap['budget']==b
        ids[k]=snap['ids']
        arm[k]=snap['texts']
        assert arm[k]==read(base(s)/'exports'/f'{k}-{b}.json')
    src=sets['set']
    ctrls=pooled(src['members'][:nn],check=check)
    n=used(s,b)
    ctrls['actual']=upto(src,n//2)
    regular=upto(src,nn)
    strongest=max(regular,key=lambda m:m['individual'])
    ctrls['same']=[strongest]*3
    for k,members in ctrls.items():
        ids[k]=[m['id']for m in members]
        arm[k]=[m['skill']for m in members]
    hist=opt_history(s,b)
    arm['opt']=[hi[-1]['skill']for hi in hist]
    assert arm['opt']==read(base(s)/'exports'/f'opt-{b}.json')
    ids['opt']=[h[-1]['tag']for h in hist]
    arm['start']=[S0]*3
    ids['start']=['starter']*3
    assert all(len(t)==3 for t in arm.values())
    return dict(seed=s,opportunities=b,opt_completed=n,actual_b=n//2*2,docs=arm,ids=ids,
        pool_unique=len(set(m['skill']for m in src['members'][:nn])),
        signature=env.digest(arm))
def release(s,b):
    d=base(s)/'locked';d.mkdir(exist_ok=True)
    p=d/f'b{b}.json'
    z=selections(s,b)
    lock(p,z)
    return z
if __name__=='__main__':
    for s in c.OLD_SEEDS:
        state=gen.data(s,'set')
        for b in (36,72):
            out=pooled(state['members'][:b//2],check=True)
            print(s,b,used(s,b),[m['id']for m in upto(state,b//2)],{k:[m['id']for m in v]for k,v in out.items()})
        for j in range(3,37):
            assert len(upto(state,j))==3
    print('All archived choices and completed-count checks passed.')

