"""Plot paired TSP performance against a common geometric lower bound per map."""
import csv, json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
root=Path(__file__).resolve().parents[2] / 'experiments/motivation'
out=Path(__file__).resolve().parents[2]/'outputs'
rows={r['id']:r for r in csv.DictReader((root/'runs/round1/scores.csv').open())}
maps=json.loads((root/'data/maps.json').read_text())
def bound(coords):
    p=np.asarray(coords)
    d=np.linalg.norm(p[:,None]-p[None,:],axis=2)
    # Prim tree on all non-depot cities, plus the two cheapest distinct depot edges.
    nearest=d[1,1:].copy()
    nearest[0]=np.inf
    visited=np.zeros(len(nearest),bool)
    visited[0]=True
    tree=0.
    for _ in range(len(nearest)-1):
        j=np.argmin(nearest); tree+=nearest[j]; visited[j]=True
        nearest=np.minimum(nearest,d[j+1,1:]); nearest[visited]=np.inf
    return tree+sum(np.partition(d[0,1:],1)[:2])
q=[]; wins=[]
for m in maps:
    r=rows[m['id']]; costs=np.array([float(r[k]) for k in 'AB']); lb=bound(m['coordinates'])
    assert 0<lb<=min(costs)+1e-9
    q.append(100*lb/costs);wins.append(np.argmin(costs))
v=np.array(q); t=np.arange(len(v))*2*np.pi/len(v)
fig,ax=plt.subplots(figsize=(9,8),subplot_kw={'projection':'polar'})
fig.subplots_adjust(top=.84,bottom=.18,left=.08,right=.92)
colors=['#096d86','#d86617']
ax.set_theta_direction(-1); ax.set_theta_zero_location('N')
for j in (0,1):
    ax.plot(np.r_[t,t[0]],np.r_[v[:,j],v[0,j]],color=colors[j],lw=1.5,label='Skill '+'AB'[j])
ax.bar(t,np.full(len(t),3),bottom=102,width=2*np.pi/128*.94,color=[colors[j] for j in wins],linewidth=0)
ax.set_ylim(0,106);ax.set_yticks([25,50,75,100],labels=['25','50','75','100'])
ax.set_rlabel_position(6);ax.tick_params(axis='y',labelsize=8)
ax.set_xticks(t[[16,48,80,112]],['3 clusters · tight','3 clusters · loose','10 clusters · tight','10 clusters · loose'])
for a in t[::32]: ax.plot([a-np.pi/128]*2,[0,105],color='#adb6b8',lw=.7,zorder=0)
ax.grid(color='#d6dfe0',lw=.6);ax.spines['polar'].set_visible(False)
fig.suptitle('A and B on 128 individual TSP maps',fontsize=19,weight='bold',y=.965)
fig.text(.5,.91,'One spoke per map. Farther out means a shorter tour on that map.',ha='center')
fig.legend(loc='lower center',bbox_to_anchor=(.5,.09),ncol=2,frameon=False)
fig.text(.5,.055,'Outer band = shorter tour: A wins 126 maps, B wins 2. Each sector contains 32 maps.',ha='center')
fig.text(.5,.024,'Radius = 100 × one-tree lower bound / tour length. 100 is a bound, not a known optimum.',ha='center',fontsize=9)
for fmt in ('png','pdf'):fig.savefig(out/f'motivation-tsp-instance-radar.{fmt}',dpi=190)
print(np.bincount(wins), [(m['id'],v[i].round(1).tolist()) for i,m in enumerate(maps) if wins[i]==1])
