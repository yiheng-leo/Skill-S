from experiment import *
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
sel=json.loads((root/'selection.json').read_text()); ix=sel['indices'];v=np.load(root/'confirmation.npy')
a=v[...,ix].reshape(-1,3);allv=v.reshape(-1,len(names))
scores=100*allv.min(1)[:,None]/a;t=np.arange(len(a))*2*np.pi/len(a)
colors=['#42825b','#8052a3','#ce641d'];neutral='#a8adb2'
low=5*math.floor(scores.min()/5); w=np.isclose(a,a.min(1)[:,None],rtol=0,atol=1e-9)
fig,ax=plt.subplots(figsize=(10,9.1),subplot_kw={'projection':'polar'})
fig.subplots_adjust(top=.835,bottom=.20,left=.12,right=.88)
ax.set_theta_offset(np.pi/2);ax.set_theta_direction(-1)
for j in range(3):ax.plot(np.r_[t,0],np.r_[scores[:,j],scores[0,j]],color=colors[j],lw=1.45,ls=['-','--','-.'][j],label=sel['names'][j])
ax.bar(t,2.6,bottom=101,width=.94*2*np.pi/len(t),color=[colors[r.argmax()] if sum(r)==1 else neutral for r in w],linewidth=0)
for i in range(9):
    angle=t[i*24]-.5*(t[1]-t[0]);ax.plot([angle]*2,[low,108],color='#374751',lw=1.25 if i%3==0 else .55,alpha=.7)
for f,c in enumerate(['#bed7ec','#ebce9f','#a7d9cf']):
    mid=(72*f+35.5)*t[1];ax.bar(mid,3.3,bottom=105,width=2*np.pi/3-.018,color=c)
    rot=90-mid*180/np.pi
    rot=rot-90 if math.sin(mid)>=0 else rot+90
    ax.text(mid,125,families[f],rotation=0,ha='center',va='center',fontweight='bold',fontsize=12)
for j,label in enumerate(sum(types,[])):
    ang=(24*j+11.5)*t[1];ax.text(ang,112,label,ha='center',va='center',fontsize=8.6)
ax.set_xticks([]);ax.set_ylim(low,129);ax.set_yticks(np.arange(low+5,101,10));ax.tick_params(axis='y',labelsize=8);ax.grid(alpha=.24);ax.spines['polar'].set_visible(False)
fig.suptitle('Where do routing strategies win?',fontsize=22,weight='bold',y=.96)
fig.text(.5,.908,'216 held-out instances · 3 problems · 3 instance types per problem · 24 spokes per type',ha='center')
fig.legend(loc='lower center',bbox_to_anchor=(.5,.112),ncol=3,frameon=False)
fig.text(.5,.085,'Winner strip: shortest tour among the three displayed strategies. Gray = shared first place.',ha='center',fontsize=10)
fig.text(.5,.052,'Radial scale: 100 × shortest of all nine candidate solutions / displayed solution length. Farther out is better.',ha='center',fontsize=9)
for ext in ['png','pdf']:fig.savefig(root/('cross-routing.'+ext),dpi=200,bbox_inches='tight')
print('strict wins per type',wins(v,ix).sum(axis=2).tolist())
print('mean relative to best of all nine by problem',np.round((100*(v/v.min(axis=-1,keepdims=True)-1)).mean(axis=(1,2))[:,ix],2))
