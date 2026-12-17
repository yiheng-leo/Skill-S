"""Plot observed checkpoints only. Shading is across independent training seeds."""
import os
os.environ.setdefault('MPLCONFIGDIR','/tmp/skill-s-mpl-cache')
from itertools import accumulate
from pathlib import Path
import json,statistics as st, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parent
load=lambda p:json.loads(p.read_text())
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
seeds=(42,43,44)
colors={'Skill-S':'#16615e','SkillOpt (paper-style)':'#ad4d13','SkillOpt (fast)':'#8265a0','Fixed text':'#65717d'}
x=[3,6,9,12,15,18,21]
def decorate(ax,title,xlabel,xticks):
    ax.set_title(title,loc='left',fontweight='bold',fontsize=12);ax.set_xlabel(xlabel);ax.set_xticks(xticks)
    ax.grid(axis='y',color='#dedede',lw=.7);ax.set_axisbelow(True)
def render(fig,name):
    fig.savefig(ROOT/(name+'.png'),dpi=210,bbox_inches='tight');fig.savefig(ROOT/(name+'.pdf'),bbox_inches='tight');plt.close(fig)
def curves():
    data=load(ROOT/'curves.json')
    data['SkillOpt (fast)']=data.pop('SkillOpt')
    data['SkillOpt (paper-style)']={str(s):load(ROOT/'opt-full'/f'seed-{s}'/'frozen.json')['21']['scores'] for s in seeds}
    if (ROOT/'rich-freeze.json').exists():
        colors['Skill-S (case feedback)']='#2364ad'
        data['Skill-S (case feedback)']={str(s):[r['selection_mean'] for r in load(ROOT/'skills'/f'{s}-sequential-tracefeedback.json')['history'] if r['slot']==2] for s in seeds}
    fig,axes=plt.subplots(1,2,figsize=(10.8,4),layout='constrained',sharey=True)
    for m,c in colors.items():
        arr=np.array([data[m][str(i)] for i in seeds]);best=np.maximum.accumulate(arr,axis=1)
        mu=best.mean(axis=0);sd=best.std(axis=0,ddof=1)
        axes[0].fill_between(x,mu-sd,mu+sd,color=c,alpha=.12,step='post',linewidth=0)
        axes[0].step(x,mu,where='post',lw=2,color=c,label=m);axes[0].scatter(x,mu,s=16,color=c)
        axes[1].plot(x,arr.mean(axis=0),lw=2,color=c,marker='o',ms=3.5,label=m)
    decorate(axes[0],'Best portfolio seen so far','Cumulative candidate slots',x)
    decorate(axes[1],'Portfolio retained at each round','Cumulative candidate slots',x)
    axes[0].set_ylabel('Mean selection score (higher is better)')
    axes[0].legend(frameon=False,fontsize=9)
    render(fig,'outer-search')
    fig,axes=plt.subplots(1,3,figsize=(11.4,3.4),layout='constrained',sharey=True)
    for ax,s in zip(axes,seeds):
        for m,c in colors.items():ax.step(x,list(accumulate(data[m][str(s)],max)),where='post',lw=1.8,color=c,label=m)
        decorate(ax,f'Training seed {s}','Candidate slots',x)
    axes[0].set_ylabel('Best selection score');axes[-1].legend(frameon=False,fontsize=8)
    render(fig,'seeds')
    fig,ax=plt.subplots(figsize=(6.8,4.0),layout='constrained')
    for slot,name,c in zip(range(3),['Immediate cost','Preserve options','Tight fit'],['#225e90','#ab592b','#258270']):
        arr=[]
        for seed in seeds:
            data=load(ROOT/'control'/f'{seed}.json')
            arr.append(list(accumulate([st.mean(r['selection']) for r in data if r['slot']==slot],max)))
        arr=np.array(arr)
        mu=arr.mean(axis=0);sd=arr.std(axis=0,ddof=1);xx=list(range(2,15,2))
        ax.fill_between(xx,mu-sd,mu+sd,color=c,alpha=.10,step='post',lw=0)
        ax.step(xx,mu,where='post',color=c,label=name,lw=2);ax.scatter(xx,mu,color=c,s=15)
    decorate(ax,'Additional searches under a fixed skill','Python drafts sampled per problem',xx)
    ax.set_ylabel('Best observed mean selection score');ax.legend(frameon=False)
    render(fig,'inner-search')
if __name__=='__main__':curves()
