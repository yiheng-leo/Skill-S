"""Render the four archived comparisons with consistent axes and typography."""
import csv,math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
out=Path(__file__).resolve().parent
cross=out.parent/'cross-routing'
within=out.parent/'cvrp-motivation/specialists/ten/preready-within-problem'
families=['TSP','CVRP','Open CVRP']
types=[['Uniform','Tight clusters','Loose clusters'],['Uniform','Clustered','Heavy demand'],['Uniform','Clustered','Heavy demand']]
green,purple,orange,blue='#187650','#72429a','#cc6718','#146baf'
cfg=[
 ('01-cross-routing','Strategy specialization across routing problems',cross/'ready-version1',[8,1,0],['Farthest insertion','Farthest-first dispatch','Nearest neighbor'],[green,purple,orange],216),
 ('02-shared-heavy-demand','Heavy-demand specialization across routing problems',cross/'shared-demand',[8,1,0,9],['Farthest insertion','Farthest-first dispatch','Nearest neighbor','Savings-based partner swaps'],[green,purple,orange,blue],432),
 ('03-within-type','Instance-level complementarity within routing distributions',cross/'within-type',[0,2,3],['Farthest insertion','Nearest neighbor','Savings-based partner swaps'],[green,orange,blue],432),
 ('04-within-cvrp','Strategy complementarity across CVRP instance types',within,[9,5,8],['Demand-weighted insertion','Cheapest insertion','Capacity-first pairing'],[green,purple,orange],120)]
def load(c):
    _,_,folder,cols,_,_,size=c
    single=folder==within
    groups={key:[] for key in ([('CVRP',t) for t in types[1]] if single else [(f,t) for f,ts in zip(families,types) for t in ts])}
    files=sorted(folder.glob('confirmation*.csv'))
    for file in files:
        with file.open() as f:
            head,*rows=csv.reader(f)
        for row in rows:
            if single:
                family='CVRP'; typ={'uniform':'Uniform','clustered':'Clustered','heavy':'Heavy demand'}[row[1]]
                seed=int(row[0].split('-')[-1]);vs=row[2:]
            else:
                family,typ=row[:2];typ='Clustered' if typ=='Clusters' else typ;seed=int(row[2]);vs=row[3:]
            vals=np.array(vs,float); costs=vals[cols]
            groups[family,typ].append((seed,100*vals.min()/costs,np.isclose(costs,costs.min(),atol=1e-9,rtol=0)))
    assert all(len(g)==len({row[0] for row in g})==size//len(groups) for g in groups.values())
    return {key:sorted(rows,key=lambda r:r[0]) for key,rows in groups.items()}
data=[load(c) for c in cfg]
low=10*math.floor(min(row[1].min() for gr in data for rows in gr.values() for row in rows)/10)
for c,groups in zip(cfg,data):
    stem,title,_,_,labels,colors,size=c
    fig=plt.figure(figsize=(8.7,8.6));ax=fig.add_axes([.045,.095,.91,.895],projection='polar')
    single=len(groups)==3
    offset=150
    ax.set_theta_direction(-1);ax.set_theta_offset(np.deg2rad(offset));ax.set_ylim(low,130);ax.set_axis_off()
    for val in range(low+10,101,10):
        ax.plot(np.linspace(0,2*np.pi,400),np.full(400,val),color='#cbd2d6',lw=.6,zorder=0)
    step=360/len(groups)
    def angle_rot(mid):
        return (offset-mid-90+90)%180-90
    for j,((fam,typ),rows) in enumerate(groups.items()):
        start=j*step;mid=start+step/2
        theta=np.deg2rad(start+(np.arange(len(rows))+.5)*step/len(rows))
        q=np.array([r[1] for r in rows])
        for k,color in enumerate(colors):
            ax.fill_between(theta,low,q[:,k],color=color,alpha=.06,linewidth=0)
            ax.plot(theta,q[:,k],color=color,lw=.85)
        ring=[colors[r[2].argmax()] if r[2].sum()==1 else '#a9afb3' for r in rows]
        ax.bar(theta,3,bottom=101,width=.98*np.deg2rad(step/len(rows)),color=ring,linewidth=0)
        ax.plot(np.deg2rad([start]*2),[low,128 if j%3==0 else 117],lw=1.25 if j%3==0 else .7,color='#89949b',zorder=0)
        ax.text(np.deg2rad(mid),111,typ,rotation=angle_rot(mid),ha='center',va='center',fontsize=11)
    for j,fam in enumerate(['CVRP'] if single else families):
        mid=60 if single else 60+120*j
        shade={'TSP':'#F1F1F1','CVRP':'#D8D8D8','Open CVRP':'#BFBFBF'}[fam] if not single else '#E7E7E7'
        width=360 if single else 118.9
        ax.bar(np.deg2rad(mid),9,bottom=118,width=np.deg2rad(width),color=shade,edgecolor='none',zorder=0)
        arc_start=mid-width/2
        for edge in (118,127):
            ax.plot(np.deg2rad(np.linspace(arc_start,mid+width/2,180)),np.full(180,edge),color='#AAAAAA',lw=.55,zorder=1)
        ax.text(np.deg2rad(mid),122.5,fam,rotation=angle_rot(mid),ha='center',va='center',weight='bold',fontsize=13)
    for val in range(20,101,20):
        if val<=low:continue
        ax.text(np.deg2rad(240),val,str(val),ha='center',va='center',fontsize=8,color='#465059',bbox={'fc':'white','ec':'none','alpha':.9,'pad':.35})
    fig.legend(handles=[Line2D([],[],color=co,lw=2.3,label=la) for co,la in zip(colors,labels)],loc='center',bbox_to_anchor=(.5,.059),frameon=False,ncol=2 if len(colors)==4 else 3,handlelength=2,columnspacing=1.6,fontsize=11)
    for ext in ('png','pdf'):fig.savefig(out/(stem+'.'+ext),dpi=200)
    plt.close(fig)
