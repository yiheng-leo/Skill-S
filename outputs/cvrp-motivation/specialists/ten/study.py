"""Select a specialist per group on discovery maps, freeze, and confirm on fresh maps."""
import sys,math,itertools,csv,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from explicit_rules import compact,pairing,cost
from prepare import triplet
labels=['Compact anchor','Partner reassignment','Angular sweep','Radial sweep','Depot savings','Seed insertion','Regret insertion','Far insertion','Balanced pairing','Demand insertion']
groups=['uniform','clustered','heavy']
def sweep(p,q,dem,d,radial):
    angle=lambda j:math.atan2(p[j][1]-p[0][1],p[j][0]-p[0][0])
    seq=sorted(range(1,len(dem)),key=angle);best=float('inf')
    for k in range(len(seq)):
        ordered=seq[k:]+seq[:k];rs=[];r=[];load=0
        for j in ordered:
            if load+dem[j]>q:rs.append(r);r=[];load=0
            r.append(j);load+=dem[j]
        rs.append(r)
        if radial:rs=[sorted(r,key=lambda j:d[0][j]) for r in rs]
        c=sum(cost(r,d) for r in rs)
        if c<best:best=c;routes=rs
    return routes
def insert(q,dem,d,mode):
    left=set(range(1,len(dem)));rs=[]
    while left:
        seed=min(left,key=lambda j:(-d[0][j],j));r=[seed];left.remove(seed);room=q-dem[seed]
        while True:
            opts=[]
            for j in sorted(left):
                if dem[j]>room:continue
                edges=sorted((d[a][j]+d[j][b]-d[a][b],k) for k,(a,b) in enumerate(zip([0]+r,r+[0])))
                delta,k=edges[0]
                priority={'Seed insertion':delta,'Regret insertion':-(edges[1][0]-delta),'Far insertion':-min(d[j][v] for v in r),'Demand insertion':delta/dem[j]}[mode]
                opts.append((priority,delta,j,k))
            if not opts:break
            _,_,j,k=min(opts);r.insert(k,j);room-=dem[j];left.remove(j)
        rs.append(r)
    return rs
def savings(q,dem,d):
    rs={i:[i] for i in range(1,len(dem))};owner={i:i for i in rs}
    for _,i,j in sorted((d[i][j]-d[i][0]-d[j][0],i,j) for i,j in itertools.combinations(rs,2)):
        x,y=owner[i],owner[j];a,b=rs[x],rs[y]
        if x==y or i not in (a[0],a[-1]) or j not in (b[0],b[-1]) or sum(dem[z] for z in a+b)>q:continue
        rs[x]=(a if a[-1]==i else a[::-1])+(b if b[0]==j else b[::-1]);del rs[y]
        for v in b:owner[v]=x
    return list(rs.values())
def balanced(q,dem,d):
    left=set(range(1,len(dem)));rs=[]
    while left:
        i=max(left,key=lambda j:(dem[j],d[0][j],-j));left.remove(i);r=[i];room=q-dem[i]
        while True:
            opts=[j for j in left if dem[j]<=room]
            if not opts:break
            j=min(opts,key=lambda j:(room-dem[j],d[r[-1]][j]-d[0][j],j));r.append(j);left.remove(j);room-=dem[j]
        rs.append(r)
    return rs
def evaluate(offset,name):
    result=[]
    for i in range(40):
        for m in triplet(offset+i):
            p=m['coordinates'];q=m['capacity'];dm=m['demands'];d=[[math.dist(a,b) for b in p] for a in p];vs=[]
            for idx,label in enumerate(labels):
                if idx==0:r=compact(q,dm,d)
                elif idx==1:r=pairing(q,dm,d)
                elif idx in (2,3):r=sweep(p,q,dm,d,idx==3)
                elif idx==4:r=savings(q,dm,d)
                elif idx==8:r=balanced(q,dm,d)
                else:r=insert(q,dm,d,label)
                assert sorted(sum(r,[]))==list(range(1,len(p))) and all(sum(dm[j] for j in a)<=q for a in r)
                vs.append(sum(cost(a,d) for a in r))
            result.append([m['id'],m['distribution'],*vs])
    result.sort(key=lambda r:(groups.index(r[1]),int(r[0].split('-')[-1])))
    with (root/(name+'.csv')).open('w') as f:
        w=csv.writer(f);w.writerow(['id','group',*labels]);w.writerows(result)
    return np.array([r[2:] for r in result])
def plot(v,ix,name,colors):
    fig,ax=plt.subplots(figsize=(8,7),subplot_kw={'projection':'polar'});fig.subplots_adjust(top=.81,bottom=.2)
    t=np.arange(120)*np.pi/60; a=v[:,ix]; score=100*v.min(axis=1)[:,None]/a
    low=5*math.floor(score.min()/5)
    for k,(j,c) in enumerate(zip(ix,colors)):ax.plot(np.r_[t,0],np.r_[score[:,k],score[0,k]],color=c,label=labels[j],lw=1.3)
    ws=np.isclose(a,a.min(axis=1)[:,None],atol=1e-9,rtol=0)
    ax.bar(t,1.8,bottom=101,width=.048,color=[colors[np.argmax(w)] if w.sum()==1 else '#aaaaaa' for w in ws],linewidth=0)
    ax.set_theta_offset(np.pi/2);ax.set_theta_direction(-1);ax.set_ylim(low,103);ax.set_xticks(t[[20,60,100]],['Uniform','Clustered','Heavy demand']);ax.grid(alpha=.25)
    fig.suptitle('CVRP strategies on 120 untouched confirmation maps',fontsize=16,weight='bold',y=.96)
    fig.text(.5,.902,'One spoke per map. Outer ring = winner among displayed rules (gray = tie).',ha='center')
    fig.legend(loc='lower center',bbox_to_anchor=(.5,.075),ncol=2,frameon=False)
    fig.text(.5,.033,'Score = 100 × shortest of all ten tours / displayed tour length. Higher is better.',ha='center',fontsize=9)
    for ext in ('png','pdf'):fig.savefig(root/(name+'.'+ext),dpi=180)
    plt.close(fig)
def counts(v,ix):
    a=v[:,ix];w=np.isclose(a,a.min(axis=1)[:,None],rtol=0,atol=1e-9);strict=w&(w.sum(axis=1)[:,None]==1)
    return strict.reshape(3,40,len(ix)).sum(axis=1)
dis=evaluate(300,'discovery')
# One distinct designated specialist per group; maximize weakest designated win count,
# then total designated wins. Tie break by fixed candidate order.
def criterion(ix):
    n=counts(dis,ix).diagonal();return (min(n),sum(n))
ix=max(itertools.permutations(range(10),3),key=criterion)
(root/'selection.json').write_text(json.dumps({'indices':ix,'ordered_specialists':[labels[j] for j in ix],'discovery_counts':counts(dis,ix).tolist()},indent=2))
v=evaluate(600,'confirmation');colors=['#17835b','#794ba3','#d36311','#236898']
plot(v,list(ix),'selected-three',colors[:3])
for n,part in enumerate(([0,1,2],[3,4,5],[6,7,8,9]),1):plot(v,part,'candidate-panel-'+str(n),colors[:len(part)])
print([labels[j] for j in ix],counts(v,ix),flush=True)
