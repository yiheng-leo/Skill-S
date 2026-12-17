"""Plot both independent confirmation batches in fixed order, without sorting by winner."""
from search import *
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sel=json.loads((root/'selection.json').read_text())['winner']
allv=[]
for i in (1,2):
    with (root/f'confirmation-{i}.csv').open() as f:
        rr=list(csv.reader(f));assert len(rr)==217
    z=np.array([r[3:] for r in rr[1:]],float).reshape(24,3,3,10).transpose(1,2,0,3);allv.append(z)
v=np.concatenate(allv,axis=2);n=v.shape[2];a=v[...,old+[9]]
w=wins(v,9);counts=w.sum(2);gaps=100*(v[...,9]/v[...,old].min(-1)-1)
print(sel,counts.tolist(),'mean gap',np.round(gaps.mean(2),2).tolist())
print('all 10 heavy wins',[(v[f,2,:,9]<v[f,2,:,:9].min(-1)-1e-9).sum() for f in (1,2)])
print('paired new D unique wins uniform -> heavy',[(~w[f,0,:,3]&w[f,2,:,3]).sum() for f in (1,2)],'shared heavy wins',sum(w[1,2,:,3]&w[2,2,:,3]))
scores=(100*v.min(-1,keepdims=True)/a).reshape(-1,4);t=np.arange(len(scores))*2*np.pi/len(scores)
colors=['#168457','#7746a7','#cf6816','#126ba6'];labels=['A · Farthest insertion','B · Farthest seed','C · Nearest next','D · '+sel]
lo=5*math.floor(scores.min()/5)
fig=plt.figure(figsize=(13,8.2));ax=fig.add_axes([.045,.14,.61,.70],projection='polar')
ax.set_theta_offset(np.pi/2);ax.set_theta_direction(-1)
for i,(c,label) in enumerate(zip(colors,labels)):
    values=np.r_[scores[:,i],scores[0,i]];angles=np.r_[t,2*np.pi]
    ax.fill(angles,values,color=c,alpha=.055,lw=0)
    ax.plot(angles,values,color=c,lw=.72,label=label)
ring=[colors[r.argmax()] if r.any() else '#aab2b5' for r in w.reshape(-1,4)]
ax.bar(t,3.7,bottom=101,width=.99*t[1],color=ring,linewidth=0)
for f,color in enumerate(['#b7d8ea','#f2d49d','#b3dbcc']):
    ang=(f+.5)*2*np.pi/3-t[1]/2
    ax.bar(ang,2.6,bottom=106,width=2*np.pi/3-.018,color=color)
    ax.text(ang,133,ref.families[f],ha='center',va='center',weight='bold',fontsize=12)
for j,typ in enumerate(sum(ref.types,[])):
    ang=(j+.5)*2*np.pi/9-t[1]/2;div=j*2*np.pi/9-t[1]/2
    ax.text(ang,116,typ,ha='center',va='center',fontsize=8,weight='bold' if typ=='Heavy demand' else 'normal')
    ax.plot([div]*2,[lo,108],lw=1.15 if j%3==0 else .5,color='#73838a')
ax.set_ylim(lo,135);ax.set_xticks([]);ax.set_yticks(np.arange(lo+10,101,20));ax.tick_params(labelsize=7);ax.grid(alpha=.26);ax.spines['polar'].set_visible(False)
ax2=fig.add_axes([.69,.3,.27,.38]);x=np.arange(3);width=.35
for f,off,c in [(1,-.175,'#527b90'),(2,.175,'#2c7166')]:
    bars=ax2.bar(x+off,counts[f,:,3],width,color=c,label=ref.families[f])
    ax2.bar_label(bars,padding=3,fontsize=10)
ax2.set_xticks(x,['Uniform','Clustered','Heavy\ndemand']);ax2.set_ylim(0,n+6);ax2.set_ylabel('Maps won outright (out of 48)')
ax2.spines[['right','top']].set_visible(False);ax2.legend(loc='upper center',bbox_to_anchor=(.5,-.19),ncol=2,frameon=False);ax2.set_title('Where does D win?',loc='left',weight='bold')
fig.text(.06,.94,'Does the same skill help with heavy demand in two routing problems?',fontsize=19,weight='bold')
fig.text(.06,.89,'432 held-out cases · two independent sets of matched maps · four displayed rules',fontsize=12)
fig.legend(handles=ax.lines[:0]+[Line2D([],[],color=c,lw=2,label=l) for c,l in zip(colors,labels)],loc='lower center',bbox_to_anchor=(.5,.084),ncol=4,frameon=False)
fig.text(.5,.067,'Winner strip = shortest tour among A–D; gray = tie. Radius = 100 × best length among all ten scored rules / displayed length.',ha='center',fontsize=9)
for fmt in ('png','pdf'):fig.savefig(root/('shared-heavy-demand.'+fmt),dpi=190)
