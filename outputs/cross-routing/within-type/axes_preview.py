"""Redraw the frozen four-rule results with two concentric tiers of axis labels."""
from pathlib import Path
import csv
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
root=Path(__file__).resolve().parent
families=['TSP','CVRP','Open CVRP']
types=[['Uniform','Tight clusters','Loose clusters'],['Uniform','Clustered','Heavy demand'],['Uniform','Clustered','Heavy demand']]
groups={(f,g):[] for f,gs in zip(families,types) for g in gs}
for i in (1,2):
    with (root/f'confirmation-{i}.csv').open() as file:
        header,*rows=csv.reader(file)
    for f,g,seed,*values in rows:
        groups[f,'Clustered' if g=='Clusters' else g].append((int(seed),list(map(float,values))))
assert all(len(rows)==48 for rows in groups.values())
v=np.array([[x for _,x in sorted(rows)] for rows in groups.values()])
q=100*v.min(-1,keepdims=True)/v
w=np.isclose(v,v.min(-1,keepdims=True),atol=1e-9,rtol=0)
winner=np.where(w.sum(-1)==1,w.argmax(-1),4)
colors=['#187650','#72429A','#cc6718','#146baf','#adb4ba']
names=['A   Farthest insertion','B   Outward-biased trips','C   Nearest customer','D   Partner swaps']
low=10*np.floor(q.min()/10)
fig=plt.figure(figsize=(12.4,9.2),facecolor='white')
ax=fig.add_axes([.025,.13,.65,.74],projection='polar')
ax.set_theta_direction(-1);ax.set_theta_offset(np.deg2rad(150))
ax.set_ylim(low,131);ax.set_axis_off()
def arc(start,end,r,**kwargs):
    ang=np.deg2rad(np.linspace(start,end,100));ax.plot(ang,[r]*100,**kwargs)
for r in np.arange(low+10,101,10):
    arc(0,360,r,color='#c7cdd1',lw=.65,zorder=0)
for j,((family,typ),data) in enumerate(groups.items()):
    start=j*40;theta=np.deg2rad(start+(np.arange(48)+.5)*40/48)
    for k in range(4):
        ax.fill_between(theta,low,q[j,:,k],color=colors[k],alpha=.045,lw=0)
        ax.plot(theta,q[j,:,k],color=colors[k],lw=.85)
    ax.bar(theta,3,bottom=102,width=np.deg2rad(40/48)*.96,color=[colors[k] for k in winner[j]],lw=0)
    ax.plot([np.deg2rad(start)]*2,[low,129 if j%3==0 else 117],lw=1.4 if j%3==0 else .7,color='#7c8993',zorder=0)
    deg=start+20;rot=(60-deg+90)%180-90
    ax.text(np.deg2rad(deg),112,typ,rotation=rot,ha='center',va='center',fontsize=10)
for j,f in enumerate(families):
    deg=60+120*j;ang=np.deg2rad(deg);rot=(60-deg+90)%180-90
    ax.bar(ang,10,bottom=118,width=np.deg2rad(119),color=['#deecf6','#f5e6d2','#dcefec'][j],lw=0)
    ax.text(ang,123,f,rotation=rot,va='center',ha='center',weight='bold',fontsize=13)
for r in np.arange(low+10,101,10):
    if r%20==0 or r==100:
        ax.text(np.deg2rad(240),r,str(int(r)),color='#374451',ha='center',va='center',fontsize=8,bbox=dict(boxstyle='round,pad=.13',fc='white',ec='none',alpha=.92))
fig.text(.055,.94,'Where does each routing rule win?',fontsize=23,weight='bold')
fig.text(.056,.89,'432 held-out cases   /   3 routing problems   /   48 maps per instance type',fontsize=12,color='#4a5966')
bx=fig.add_axes([.71,.31,.25,.37])
c=np.array([np.bincount(winner[j],minlength=5) for j in (6,7)])
for j in range(4):
    bars=bx.bar(np.arange(2)+(j-1.5)*.18,c[:,j],.17,color=colors[j])
    for b in bars:
        if b.get_height():bx.text(b.get_x()+b.get_width()/2,b.get_height()+.7,str(int(b.get_height())),ha='center',fontsize=10)
bx.set(xticks=[0,1],xticklabels=['Uniform','Clustered'],ylim=(0,48),yticks=[0,12,24,36,48],ylabel='Maps won out of 48')
bx.set_title('Inside Open CVRP',loc='left',fontsize=15,weight='bold',pad=12)
bx.spines[['right','top']].set_visible(False);bx.grid(axis='y',alpha=.2);bx.set_axisbelow(True)
fig.legend(handles=[Line2D([],[],color=c,label=n,lw=2.5) for c,n in zip(colors,names)],loc='lower center',bbox_to_anchor=(.5,.071),ncol=4,frameon=False)
fig.text(.5,.049,'Colored rim = winning rule on each map. Curves = 100 × shortest of the four routes / route length. Higher is better.',ha='center',fontsize=10)
print('Lower bound:',low,'Sidebar:',c.tolist())
for ext in ('png','pdf'):fig.savefig(root/f'within-type-clear-axes.{ext}',dpi=190)
