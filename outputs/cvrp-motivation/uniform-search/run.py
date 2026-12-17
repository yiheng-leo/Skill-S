"""Discovery search for within-CVRP specialization; lock a triple, then validate twice."""
import math,csv,itertools,sys,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'specialists'))
from prepare import triplet
from explicit_rules import cost,compact,pairing
groups=['Uniform','Clustered','Heavy demand']
names=['Neighborhood anchor','Partner reassignment','Angular sectors','Tour then split','Ordered sweep split','Savings (standard)','Savings (distance-weighted)','Savings (depot-weighted)','Sweep and uncross','Shortest links']
def twoopt(r,d):
    while True:
        val=-1e-10;pick=None
        for i in range(len(r)-1):
            a=r[i-1] if i else 0;b=r[i]
            for j in range(i+1,len(r)):
                c=r[j];e=r[j+1] if j+1<len(r) else 0
                delta=d[a][c]+d[b][e]-d[a][b]-d[c][e]
                if delta<val:val=delta;pick=i,j
        if pick is None:return r
        i,j=pick;r[i:j+1]=r[i:j+1][::-1]
def merge(dm,d,w):
    rs={i:[i] for i in range(1,len(dm))};owner={i:i for i in rs}
    for _,i,j in sorted((w*d[i][j]-(d[0][i]+d[0][j] if w<5 else 0),i,j) for i,j in itertools.combinations(rs,2)):
        x,y=owner[i],owner[j];a,b=rs[x],rs[y]
        if x==y or i not in (a[0],a[-1]) or j not in (b[0],b[-1]) or sum(dm[k] for k in a+b)>40:continue
        rs[x]=(a if a[-1]==i else a[::-1])+(b if b[0]==j else b[::-1]);del rs[y]
        for k in b:owner[k]=x
    return list(rs.values())
def split(seq,dm,d,opt):
    n=len(seq);vals=[0]+[math.inf]*n;prev=[0]*(n+1)
    for start in range(n):
        load=dist=0;last=0
        for end in range(start,n):
            j=seq[end];load+=dm[j]
            if load>40:break
            dist+=d[last][j];last=j;v=vals[start]+dist+d[j][0]
            if v<vals[end+1]:vals[end+1]=v;prev[end+1]=start
    r=[];i=n
    while i:
        j=prev[i];r.append(seq[j:i]);i=j
    return [twoopt(z,d) for z in r] if opt else r
def evaluate(seed,file,n):
    allv=np.zeros((3,n,len(names)))
    with (root/file).open('w') as fp:
        writer=csv.writer(fp);writer.writerow(['group','seed',*names])
        for i in range(n):
            for g,m in enumerate(triplet(seed+i)):
                p=m['coordinates'];dm=m['demands'];d=[[math.dist(a,b) for b in p] for a in p]
                angular=sorted(range(1,len(dm)),key=lambda j:math.atan2(p[j][1]-p[0][1],p[j][0]-p[0][0]))
                giant=twoopt(angular.copy(),d)
                routes=[compact(40,dm,d),pairing(40,dm,d)]
                for order,opt in [(angular,True),(giant,False),(angular,False)]:
                    variants=[split(order[k:]+order[:k],dm,d,opt) for k in range(0,len(order),5)]
                    routes.append(min(variants,key=lambda rs:sum(cost(z,d) for z in rs)))
                routes.extend(merge(dm,d,w) for w in (1,1.8,.5))
                routes.append(split(giant,dm,d,True));routes.append(merge(dm,d,10))
                for k,rs in enumerate(routes):
                    assert sorted(sum(rs,[]))==list(range(1,len(dm))) and all(sum(dm[j] for j in z)<=40 for z in rs)
                    allv[g,i,k]=sum(cost(z,d) for z in rs)
                writer.writerow([groups[g],m['seed'],*allv[g,i]])
    return allv
def wins(v,ix):
    a=v[...,list(ix)];w=np.isclose(a,a.min(axis=-1,keepdims=True),rtol=0,atol=1e-9)
    return w&(w.sum(axis=-1,keepdims=True)==1)
def rank(ix):
    c=wins(dis,ix).sum(axis=1);u=c[0,0]
    return (min(c.diagonal()),u-max(c[1:,0]),sum(c.diagonal()))
dis=evaluate(8000,'discovery.csv',40)
ix=max(itertools.permutations(range(len(names)),3),key=rank)
(root/'selection.json').write_text(json.dumps({'skills':[names[j] for j in ix],'counts':wins(dis,ix).sum(1).tolist()},indent=2))
vs=[evaluate(s,f'confirmation-{i+1}.csv',40) for i,s in enumerate((9000,10000))]
v=np.concatenate(vs,axis=1);a=v[...,list(ix)]
print([names[j] for j in ix],[wins(z,ix).sum(1).tolist() for z in vs],flush=True)
print('gaps vs other best',[[round(np.mean(100*(a[g,:,j]/np.delete(a[g],j,axis=1).min(1)-1)),2) for j in range(3)] for g in range(3)])
print('wins vs all',wins(v,range(len(names))).sum(1)[:,list(ix)])
colors=['#1f865d','#82539e','#d56e22'];q=(100*v.min(axis=2)[:,:,None]/a).reshape(-1,3);t=np.arange(len(q))*2*np.pi/len(q)
fig,ax=plt.subplots(figsize=(8.6,7.6),subplot_kw={'projection':'polar'});fig.subplots_adjust(top=.82,bottom=.19)
for j,k in enumerate(ix):
    angle=np.r_[t,t[0]]
    radius=np.r_[q[:,j],q[0,j]]
    ax.fill(angle,radius,color=colors[j],alpha=.11,linewidth=0,zorder=1)
    ax.plot(angle,radius,color=colors[j],lw=.78,label=names[k],zorder=3)
w=wins(v,ix).reshape(-1,3);ax.bar(t,2,bottom=101,width=.95*t[1],color=[colors[r.argmax()] if r.any() else '#a7adb1' for r in w],linewidth=0)
ax.set_theta_offset(np.pi/2);ax.set_theta_direction(-1);ax.set_ylim(5*math.floor(q.min()/5),104);ax.set_xticks(t[[40,120,200]],groups);ax.grid(alpha=.23)
fig.suptitle('Which routing rule wins on uniform CVRP maps?',y=.95,fontsize=18,weight='bold')
fig.text(.5,.89,'240 confirmation maps · 80 matched triplets · one spoke per map',ha='center')
fig.legend(loc='lower center',bbox_to_anchor=(.5,.083),frameon=False,ncol=3)
fig.text(.5,.053,'Ring: shortest among the three displayed rules. Gray = tie.',ha='center')
fig.text(.5,.025,'Radius: 100 × shortest tour among all ten rules / displayed tour length.',ha='center',fontsize=9)
for ext in ('png','pdf'):fig.savefig(root/f'uniform.{ext}',dpi=180)
