"""Draw one spoke per instance; keep all panels on the same lower-bound scale."""
from pathlib import Path
import csv,json,math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
root=Path(__file__).resolve().parent
maps={m['id']:m for m in json.loads((root/'instances.json').read_text())}
kinds=['uniform','clustered','heavy']
with (root/'scores-explicit.csv').open() as f: rows=sorted(csv.DictReader(f),key=lambda r:(kinds.index(r['group']),int(r['triplet'])))
assert len(rows)==len(maps)==120
def bound(m):
    p=np.array(m['coordinates']); d=np.linalg.norm(p[:,None]-p[None,:],axis=2)
    # Every tour union spans all nodes. Each route also has length >= twice
    # its farthest depot distance, hence >= its load-weighted radial bound.
    visited=np.zeros(len(p),bool); visited[0]=True
    near=d[0].copy();near[0]=np.inf; mst=0.
    for _ in p[1:]:
        j=np.argmin(near);mst+=near[j];visited[j]=True
        near=np.minimum(near,d[j]);near[visited]=np.inf
    return max(mst,2*max(d[0]),2*np.dot(d[0],m['demands'])/m['capacity'])
lb=np.array([bound(maps[r['id']]) for r in rows]); angles=np.arange(120)*np.pi/60
colors=['#218246','#773da4','#df7515']
labels=['D · Sector sweep','E · Compact neighborhood','F · Partner reassignment']
length=np.array([[float(r[s]) for r in rows] for s in 'DEF'])
assert np.isfinite(length).all() and np.all(length >= lb-1e-9)
q=100*np.nanmin(length,axis=0)/length
best=length.min(axis=0)
won=np.isclose(length,best,atol=1e-9,rtol=0)
ring=[colors[np.argmax(w)] if sum(w)==1 else '#aeb2b6' for w in won.T]
fig,ax=plt.subplots(figsize=(8.7,8),subplot_kw={'projection':'polar'})
fig.subplots_adjust(top=.83,bottom=.19,left=.17,right=.83)
ax.set_theta_zero_location('N');ax.set_theta_direction(-1)
for name,color,line,v in zip(labels,colors,['--','-.','-'],q):
    ax.plot(np.r_[angles,angles[0]],np.r_[v,v[0]],label=name,ls=line,c=color,lw=1.45)
lo=5*math.floor(q.min()/5); hi=5*math.ceil(q.max()/5)
print('Range:',q.min(),q.max(),'axis:',lo,hi)
ax.bar(angles,1.4,bottom=hi+0.8,width=2*np.pi/120*.93,color=ring,linewidth=0)
ax.set_ylim(lo,hi+2.4); ax.set_yticks(np.arange(lo+5,hi+1,5))
ax.set_rlabel_position(10)
for label in ax.get_yticklabels():
    label.set_fontsize(8);label.set_bbox(dict(facecolor='white',edgecolor='none',alpha=.75,pad=.3))
ax.set_xticks(angles[[20,60,100]],['Uniform','Clustered','Heavy demand'])
for a in angles[::40]:ax.plot([a-np.pi/120]*2,[lo,hi+2.4],color='gray',lw=.7)
ax.grid(alpha=.25);ax.spines['polar'].set_visible(False)
fig.suptitle('Which skill wins each CVRP instance?',fontsize=20,weight='bold',y=.96)
fig.text(.5,.905,'120 fresh maps · 100 = shortest of the three tours on that map',ha='center')
fig.legend(loc='lower center',bbox_to_anchor=(.5,.085),ncol=3,frameon=False)
fig.text(.5,.055,'Outer ring marks the shortest tour. Gray indicates a tie for first.',ha='center')
fig.text(.5,.025,f'Zoomed radial scale starts at {lo}. Score = 100 × shortest valid tour among D/E/F on this map / tour length.',ha='center',fontsize=9)
for fmt in ('png','pdf'):fig.savefig(root/f'DEF-radar.{fmt}',dpi=200)
for i,k in enumerate(kinds):
    w=won[:,40*i:40*(i+1)];print(k,(w*(w.sum(axis=0)==1)).sum(axis=1),sum(w.sum(axis=0)>1))
