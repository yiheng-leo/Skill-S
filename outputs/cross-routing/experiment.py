"""Paired discovery and independent confirmation of constructive routing rules."""
import csv,itertools,json,math,random
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
families=['TSP','CVRP','Open CVRP']
types=[['Uniform','Tight clusters','Loose clusters'],['Uniform','Clusters','Heavy demand'],['Uniform','Clusters','Heavy demand']]
names=['Nearest next','Farthest seed','Sweep + 2-opt','Demand insertion','Cheapest insertion','Regret insertion','Depot savings','Outward sweep','Farthest insertion']
def batch(seed):
    for i in range(24):
        rng=random.Random(seed+i); n=40
        p0=(rng.random(),rng.random()); uniform=[p0]+[(rng.random(),rng.random()) for _ in range(n)]
        centers=[(rng.uniform(.2,.8),rng.uniform(.2,.8)) for _ in range(4)]
        latent=[(rng.choice(centers),rng.gauss(0,1),rng.gauss(0,1)) for _ in range(n)]
        def cluster(s):
            return [p0]+[(min(1,max(0,x+s*u)),min(1,max(0,y+s*v))) for (x,y),u,v in latent]
        normal=[0]+[rng.randint(1,9) for _ in range(n)]
        heavy=[0]+[rng.randint(16,28) for _ in range(n)]
        for f in range(3):
            ps=[uniform,cluster(.03),cluster(.09)] if f==0 else [uniform,cluster(.06),uniform]
            for g,p in enumerate(ps):
                yield f,g,i,p,([0]+[1]*n if f==0 else heavy if g==2 else normal)
def solve(p,dm,f):
    n=len(p)-1; cap=n if f==0 else 40; closed=f!=2
    d=[[math.dist(a,b) for b in p] for a in p]
    def cost(r):
        return sum(d[a][b] for a,b in zip([0]+r,r))+closed*d[r[-1]][0]
    def improve(r):
        while len(r)>2:
            best=-1e-10;chosen=None
            for i in range(len(r)-1):
                a=r[i-1] if i else 0;b=r[i]
                for j in range(i+1,len(r)):
                    c=r[j]; delta=d[a][c]-d[a][b]
                    if j+1<len(r) or closed:
                        e=r[j+1] if j+1<len(r) else 0;delta+=d[b][e]-d[c][e]
                    if delta<best:best=delta;chosen=i,j
            if chosen is None:break
            i,j=chosen;r[i:j+1]=r[i:j+1][::-1]
        return r
    def sweep(out):
        seq=sorted(range(1,n+1),key=lambda j:math.atan2(p[j][1]-p[0][1],p[j][0]-p[0][0]))
        best=float('inf')
        for k in range(n):
            rs=[];r=[];load=0
            for j in seq[k:]+seq[:k]:
                if load+dm[j]>cap:rs.append(r);r=[];load=0
                load+=dm[j];r.append(j)
            rs.append(r)
            if out:rs=[sorted(r,key=lambda j:d[0][j]) for r in rs]
            c=sum(cost(r) for r in rs)
            if c<best:best=c;routes=rs
        return routes if out else [improve(r) for r in routes]
    def merge():
        rs=[[i] for i in range(1,n+1)];loads=dm[1:].copy()
        while True:
            best=-float('inf');pick=None
            for j,b in enumerate(rs):
                for i in range(j):
                    if loads[i]+loads[j]>cap:continue
                    a=rs[i]
                    for x,y,flip in ((a,b,False),(b,a,True)):
                        for u,end in enumerate((x[-1],x[0])):
                            for v,start in enumerate((y[0],y[-1])):
                                # Closed savings is invariant to reversal. For open routes account for start changes.
                                gain=d[end][0]+d[0][start]-d[end][start] if closed else d[0][a[0]]+d[0][b[0]]-d[0][x[-1] if u else x[0]]-d[end][start]
                                if gain>best:best=gain;pick=i,j,flip,u,v
            if pick is None or (f!=0 and best<=1e-10):break
            i,j,flip,u,v=pick;x,y=(rs[j],rs[i]) if flip else (rs[i],rs[j])
            rs[i]=(x[::-1] if u else x)+(y[::-1] if v else y);rs.pop(j);loads[i]+=loads.pop(j)
        return rs
    def construct(mode):
        left=set(range(1,n+1));rs=[]
        while left:
            r=[];load=0
            while True:
                opts=[j for j in left if dm[j]+load<=cap]
                if not opts:break
                if mode in (0,1) or not r:
                    j=min(opts,key=lambda j:((-d[0][j] if not r and mode!=0 else d[r[-1] if r else 0][j]),j));k=len(r)
                else:
                    choices=[]
                    for j in opts:
                        inc=[(d[a][j]+d[j][b]-d[a][b],k) for k,(a,b) in enumerate(zip([0]+r,r))]
                        inc.append((d[r[-1]][j]+closed*(d[j][0]-d[r[-1]][0]),len(r)))
                        inc.sort();delta,k=inc[0]
                        priority=delta/dm[j] if mode==3 else delta if mode==4 else -(inc[1][0]-delta) if mode==5 else -min(d[j][v] for v in r)
                        choices.append((priority,delta,j,k))
                    _,_,j,k=min(choices)
                r.insert(k,j);load+=dm[j];left.remove(j)
            rs.append(r)
        return rs
    result=[]
    for k in range(len(names)):
        routes=sweep(k==7) if k in (2,7) else merge() if k==6 else construct(k)
        assert sorted(sum(routes,[]))==list(range(1,n+1)) and all(sum(dm[j] for j in r)<=cap for r in routes) and (f!=0 or len(routes)==1)
        result.append(sum(cost(r) for r in routes))
    return result
def evaluate(seed,name):
    with (root/(name+'.csv')).open('w') as fp:
        w=csv.writer(fp);w.writerow(['family','type','seed',*names]);v=np.empty((3,3,24,len(names)))
        for f,g,i,p,dm in batch(seed):
            scores=solve(p,dm,f);v[f,g,i]=scores;w.writerow([families[f],types[f][g],seed+i,*scores])
    return v
def wins(v,ids):
    a=v[...,list(ids)];w=np.isclose(a,a.min(axis=-1,keepdims=True),atol=1e-9,rtol=0);return w&(w.sum(-1,keepdims=True)==1)
if __name__=='__main__':
    v=evaluate(721000,'discovery')
    def rank(ix):
        w=wins(v,ix).sum(axis=(1,2)).diagonal();return min(w),sum(w)
    ids=max(itertools.permutations(range(len(names)),3),key=rank)
    (root/'selection.json').write_text(json.dumps(dict(names=[names[i] for i in ids],indices=ids,discovery=wins(v,ids).sum(axis=(1,2)).tolist()),indent=2))
    v=evaluate(811000,'confirmation');np.save(root/'confirmation.npy',v);print(ids,wins(v,ids).sum(axis=(1,2)),flush=True)
