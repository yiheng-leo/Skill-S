from trial import *
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
def load(file):
    with file.open() as f:
        rr=list(csv.reader(f));return np.array([r[3:] for r in rr[1:]],float).reshape(24,3,3,-1).transpose(1,2,0,3)
dis=load(root/'discovery.csv'); ids=json.loads((root/'selection.json').read_text())['ids']
best=(dis/dis.min(-1,keepdims=True)).mean(2).argmin(-1)
a=np.concatenate([load(root/f'confirmation-{j}.csv') for j in (1,2)],axis=2)
extra=sorted(set(best.flatten()))
v=np.concatenate([evaluate(seed,extra,f'benchmark-{i}.csv') for i,seed in enumerate((1181000,1191000),1)],axis=2)
for g in (0,1):
    j=best[2,g];fixed=v[2,g,:,extra.index(j)];oracle=a[2,g].min(-1)
    print('broad benchmark',g,names[j],round(np.mean(100*(fixed/oracle-1)),2),flush=True)
w=np.isclose(a,a.min(-1,keepdims=True),rtol=0,atol=1e-9);w &= w.sum(-1,keepdims=True)==1
n=48;t=np.arange(432)*2*np.pi/432
sc=(100*a.min(-1,keepdims=True)/a).reshape(-1,4);lo=5*math.floor(sc.min()/5)
colors=['#168457','#7746a7','#d66a18','#126ba6'];labels=['A · Farthest insertion','B · Outward-biased trips','C · Nearest next','D · Partner swaps']
fig=plt.figure(figsize=(13,8.2));ax=fig.add_axes([.035,.11,.62,.76],projection='polar')
ax.set_theta_offset(np.pi/2);ax.set_theta_direction(-1)
for i,c in enumerate(colors):
    x=np.r_[t,2*np.pi];y=np.r_[sc[:,i],sc[0,i]];ax.fill(x,y,color=c,alpha=.05,lw=0);ax.plot(x,y,color=c,lw=.73)
ax.bar(t,3.6,bottom=101,width=.98*t[1],color=[colors[r.argmax()] if r.any() else '#b7b7b7' for r in w.reshape(-1,4)],lw=0)
for j,typ in enumerate(sum(ref.types,[])):
    ang=(j+.5)*2*np.pi/9;start=j*2*np.pi/9-.5*t[1];ax.plot([start]*2,[lo,108],color='#77828d',lw=1 if j%3==0 else .5)
    ax.text(ang,114,typ,ha='center',va='center',size=8)
for j,f in enumerate(ref.families):
    ang=(j+.5)*2*np.pi/3;ax.bar(ang,2.5,bottom=106,width=2*np.pi/3-.02,color=['#b7d8ea','#f2d49d','#b3dbcc'][j]);ax.text(ang,132,f,ha='center',va='center',weight='bold')
ax.set_ylim(lo,135);ax.set_xticks([]);ax.set_yticks(np.arange(lo+10,101,20));ax.tick_params(labelsize=7);ax.grid(alpha=.25);ax.spines['polar'].set_visible(False)
bx=fig.add_axes([.71,.27,.26,.46]);counts=w.sum(2)
for i,c in enumerate(colors):bx.bar(np.arange(2)+(i-1.5)*.2,counts[2,:2,i],.19,color=c); 
for i in range(4):
    for j in range(2):
        if counts[2,j,i]:bx.text(j+(i-1.5)*.2,counts[2,j,i]+.8,str(counts[2,j,i]),ha='center',fontsize=9)
bx.set_xticks([0,1],['Uniform','Clustered']);bx.set_ylim(0,48);bx.set_ylabel('Maps won outright (out of 48)');bx.spines[['right','top']].set_visible(False);bx.set_title('Within the same Open CVRP type',fontsize=12,weight='bold')
fig.text(.055,.94,'When the problem and distribution are known, the winning rule can still change',fontsize=17,weight='bold')
fig.text(.055,.89,'432 held-out cases · two confirmation batches · 48 maps per problem and type',fontsize=11)
fig.legend(handles=[Line2D([],[],color=c,label=l,lw=2) for c,l in zip(colors,labels)],loc='lower center',bbox_to_anchor=(.5,.085),ncol=4,frameon=False)
fig.text(.5,.056,'Outer strip: shortest among the four displayed tours. Radius: 100 × shortest of four / displayed tour length. Farther out is better.',ha='center',fontsize=9)
for ext in ('png','pdf'):fig.savefig(root/f'within-type.{ext}',dpi=190)
