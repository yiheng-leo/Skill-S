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
with (root/'scores.csv').open() as f: rows=sorted(csv.DictReader(f),key=lambda r:(kinds.index(r['group']),int(r['triplet'])))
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
pairs=[('1A','1B','1 · Next customer'),('1A','2B','2 · First stop'),('3A','3B','3 · Depot return')]
colors=['#166887','#d36117','#b3b5b8']
fig,axes=plt.subplots(1,3,figsize=(15,6.3),subplot_kw={'projection':'polar'})
fig.subplots_adjust(left=.04,right=.96,top=.76,bottom=.23,wspace=.28)
summary={}
for (a,b,title),ax in zip(pairs,axes):
    lengths=np.array([[float(r[s]) if r[s] else np.nan for r in rows] for s in (a,b)])
    q=100*lb/lengths
    assert np.nanmax(q)<100.00001
    diff=lengths[0]-lengths[1]
    win=np.where(diff < -1e-9,0,np.where(diff>1e-9,1,2))
    win[~np.isfinite(diff)]=3
    g={}
    for i,k in enumerate(kinds):
        sl=slice(i*40,(i+1)*40); z=win[sl]
        g[k]={'A/B/tie/invalid':[int(sum(z==j)) for j in range(4)],'mean_B_percent_vs_A':float(np.nanmean(100*(lengths[1,sl]/lengths[0,sl]-1)))}
    w=win.reshape(3,40)
    summary[title]={'groups':g,'paired_uniform_to_heavy_A_to_B':int(sum((w[0]==0)&(w[2]==1))),'paired_uniform_to_heavy_B_to_A':int(sum((w[0]==1)&(w[2]==0)))}
    ax.set_theta_zero_location('N');ax.set_theta_direction(-1)
    for i in (0,1):
        ax.plot(np.r_[angles,2*np.pi],np.r_[q[i],q[i,0]],lw=1.15,color=colors[i],ls='-' if i==0 else '--')
    ax.bar(angles,4,bottom=102,width=2*np.pi/120*.94,color=[(colors+['black'])[j] for j in win],linewidth=0)
    ax.set_ylim(0,106);ax.set_yticks([25,50,75,100],labels=['25','50','75','100']);ax.tick_params(axis='y',labelsize=7)
    ax.set_xticks(angles[[20,60,100]],['Uniform','Clustered','Heavy\ndemand']);ax.tick_params(axis='x',labelsize=10,pad=4)
    for v in angles[::40]: ax.plot([v-np.pi/120]*2,[0,106],color='#9aabb2',lw=.7,zorder=0)
    ax.grid(color='#c6cfd3',lw=.5);ax.spines['polar'].set_visible(False)
    ax.set_title(title,pad=15,weight='bold',fontsize=13)
fig.suptitle('Where do the CVRP skills win?',y=.97,fontsize=22,weight='bold')
fig.text(.5,.886,'Same 120 maps in all panels · 40 per sector · one frozen heuristic per distinct skill',ha='center',fontsize=12)
fig.legend(handles=[Line2D([0],[0],color=colors[0],label='Skill A'),Line2D([0],[0],color=colors[1],ls='--',label='Skill B'),Patch(color=colors[2],label='Tie on outer ring')],loc='lower center',bbox_to_anchor=(.5,.098),ncol=3,frameon=False)
fig.text(.5,.073,'Outer ring: shorter route on each map. Curves: 100 × common lower bound / route length; farther out is better.',ha='center',fontsize=10)
for ext in ('png','pdf'):fig.savefig(root/f'cvrp-radar.{ext}',dpi=190)
(root/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary))
