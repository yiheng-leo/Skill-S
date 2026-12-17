"""Post-hoc diagnosis of a flat online bin packing curve.

No network, skill, or online evaluation is used here. A packing verified by
integer arithmetic gives an upper bound on the offline minimum. Integer prices
on item sizes, with a knapsack DP to bound the maximum price per bin, give a
lower bound. Dual prices are proposed by a small continuous flow LP. Neither
optimality nor precision of the floating-point solver is trusted. Certificates
can be rechecked using --verify, without the LP or any search.
"""
import os,sys
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
import csv,json,itertools,time,random
from collections import Counter
from statistics import fmean
from pathlib import Path
import core as c
from core import env
import packing_check as simple
import tables_abc as tb
from backend import _lock_file
NAME='packing_bounds'

def cases():
    return [(label,v) for label,panel in [('design',env.CASES['design']),('selection',env.CASES['selection']),
               ('progress',c.panel(1)),('confirmation',c.panel())] for v in panel if v['family']=='bp']

def integer_lower(items,cap,prices):
    assert set(prices)==set(items) and all(type(k)==int and 0<=k for k in prices.values())
    assert all(0<a<=cap and type(a)==int for a in items)
    # Including any number of each size relaxes the restriction on item counts.
    # Thus the maximum here bounds the price of every possible single bin.
    dp=[0]*(cap+1)
    for w,price in prices.items():
        for v in range(w,cap+1):
            dp[v]=max(dp[v],dp[v-w]+price)
    den=dp[cap]
    assert den>0
    return (sum(prices[w] for w in items)+den-1)//den

def lp_prices(items,cap):
    import numpy as np,warnings
    from scipy.optimize import linprog,OptimizeWarning
    from scipy.sparse import coo_matrix
    ct=Counter(items);sizes=sorted(ct)
    arc=[];r=[];col=[];val=[];obj=[]
    # A path starts at zero load and adds a known size at each arc.
    # It may leave unused space by taking an explicit final arc.
    for u in range(cap):
        for j,w in enumerate(sizes+[0]):
            if u+w>cap or (u==0 and w==0):continue
            v=u+w if w else cap
            index=len(arc);arc.append((u,v,w));obj.append(float(u==0))
            if u:
                r.append(u-1);col.append(index);val.append(1.)
            if v<cap:
                r.append(v-1);col.append(index);val.append(-1.)
            if w:
                r.append(cap-1+j);col.append(index);val.append(1.)
    rhs=[0.]*(cap-1)+[float(ct[w])for w in sizes]
    m=coo_matrix((val,(r,col)),shape=(len(rhs),len(arc))).tocsr()
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options detected.*',category=OptimizeWarning)
        sol=linprog(obj,A_eq=m,b_eq=rhs,method='highs',
                    options={'time_limit':1.0,'threads':1,'parallel':False})
    if not sol.success:return {i:i for i in sizes}
    dual=sol.eqlin.marginals[cap-1:]
    choices=[{i:i for i in sizes}]
    for scale in (10000000,1000,100,24):
        price={w:max(0,round(float(y)*scale))for w,y in zip(sizes,dual)}
        if max(price.values())>0:choices.append(price)
    return max(choices,key=lambda p:integer_lower(items,cap,p))

def pack(items,cap,mode):
    bins=[];left=[]
    for n in items:
        valid=[j for j,v in enumerate(left)if v>=n]
        if not valid:
            bins.append([]);left.append(cap);i=len(bins)-1
        elif mode=='first':i=valid[0]
        elif mode=='best':i=min(valid,key=left.__getitem__)
        else:i=max(valid,key=left.__getitem__)
        bins[i].append(n);left[i]-=n
    return bins

def attempt(items,cap,n,limit=16000):
    if sum(items)>n*cap:return None
    bins=[[]for _ in range(n)]
    left=[cap]*n
    # Deterministic bounded search, used only to find a valid upper certificate.
    nodes=0
    seen=set()
    def visit(i):
        nonlocal nodes
        if i==len(items):return True
        if nodes>=limit:return False
        nodes+=1
        k=(i,tuple(sorted(left)))
        if k in seen:return False
        seen.add(k)
        w=items[i];prev=None
        for j in sorted(range(n),key=left.__getitem__):
            v=left[j]
            if v==prev or v<w:continue
            prev=v
            bins[j].append(w);left[j]-=w
            if visit(i+1):return True
            left[j]+=w;bins[j].pop()
            if nodes>=limit:return False
        return False
    return [b for b in bins if b] if visit(0) else None

def fill(items,cap,n):
    """Pack the largest remaining item with a subset that fits closely."""
    rng=random.Random(471)
    for trial in range(120):
        a=list(items)
        bins=[]
        slack=n*cap-sum(a)
        while a and len(bins)<n:
            w=max(a)
            a.remove(w)
            if trial==0:a.sort(reverse=True)
            elif trial==1:a.sort()
            else:rng.shuffle(a)
            best={0:()}
            space=cap-w
            for t in a:
                for s,g in tuple(best.items()):
                    if s+t<=space and s+t not in best:
                        best[s+t]=g+(t,)
                if space in best:break
            use=max(best)
            slack-=space-use
            if slack<0:break
            for t in best[use]:a.remove(t)
            bins.append([w,*best[use]])
        if not a and slack>=0:return bins

def solve(v):
    items=v['items'];cap=v['capacity']
    desc=sorted(items,reverse=True)
    prices={w:w for w in items}
    best=min([pack(items,cap,'best')]+[pack(desc,cap,m)for m in ('first','best','worst')],key=len)
    lo=max(integer_lower(items,cap,prices),simple.certificate(v))
    if lo<len(best):
        prices=lp_prices(items,cap)
        lo=max(lo,integer_lower(items,cap,prices))
    for n in range(lo,len(best)):
        sol=attempt(desc,cap,n) or fill(desc,cap,n)
        if sol is not None:
            best=sol
            break
    return prices,best

def row(label,v,prices,bins):
    items=v['items'];cap=v['capacity']
    assert all(lst and sum(lst)<=cap for lst in bins)
    assert Counter(itertools.chain.from_iterable(bins))==Counter(items)
    assert all(type(w)==int for lst in bins for w in lst)
    lower=max(simple.certificate(v),integer_lower(items,cap,prices))
    upper=len(bins)
    bf=env.evaluation.reference_cost(v)
    assert lower<=upper<=bf and bf==len(pack(items,cap,'best'))
    return dict(panel=label,case=v['id'],group=v['group'],n=len(items),best_fit=bf,
          lower=lower,upper=upper,exact=int(lower==upper),best_fit_optimal=int(lower==bf),
          offline_can_save=int(upper<bf),bins_saved_min=bf-upper,bins_saved_max=bf-lower,
          prices=json.dumps(prices,separators=(',',':')),packing=json.dumps(bins,separators=(',',':')))

def check():
    saved=list(csv.DictReader((tb.DATA/(NAME+'.csv')).open()))
    pairs=cases()
    assert len(saved)==len(pairs)==120
    for (label,v),r in zip(pairs,saved):
        rec=row(label,v,{int(t):w for t,w in json.loads(r['prices']).items()},json.loads(r['packing']))
        assert all(str(w)==r[t]for t,w in rec.items())
    return saved

def run():
    os.nice(12)
    c.inner.D=c.HERE
    c.verify()
    c.guard()
    out=[]
    for i,(label,v)in enumerate(cases()):
        c.guard()
        with _lock_file(env.ROOT/'locks'/'cpu'):
            p,m=solve(v)
            out.append(row(label,v,p,m))
        if i%20==19:print('checked',i+1,time.strftime('%T'),flush=True)
    tb.save(NAME,out)

def brief(saved):
    for panel in ('design','selection','progress','confirmation'):
        for g in (['small-items','larger-items','all']if panel=='confirmation'else ['all']):
            rr=[r for r in saved if r['panel']==panel and (g=='all'or r['group']==g)]
            print(panel,g,len(rr),'exact, optimal BF, strictly improvable, bins saved min / max',
                 *(sum(int(r[k])for r in rr)for k in ('exact','best_fit_optimal','offline_can_save','bins_saved_min','bins_saved_max')))
if __name__=='__main__':
    if '--verify'not in sys.argv:run()
    brief(check())

