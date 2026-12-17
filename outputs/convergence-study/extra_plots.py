"""Trace adaptive stopping and the supplemental SkillOpt configuration, without padding histories."""
from itertools import accumulate
from figures import ROOT,load,plt,render,decorate,colors
import statistics as st
def run():
    fig,axes=plt.subplots(1,2,figsize=(10.8,3.9),layout='constrained')
    xs=[]
    for s,c in zip((42,43,44),['#14675d','#733e86','#bd672f']):
        d=load(ROOT/'extensions'/f'{s}.json')
        hist=[r for r in d['history'] if r['slot']==2]
        x=[r['evaluations'] for r in hist];xs.extend(x)
        best=list(accumulate([r['selection_mean'] for r in hist],max))
        axes[0].step(x,best,where='post',lw=1.9,color=c,label=f'Seed {s}')
        axes[0].scatter([x[-1]],[best[-1]],c=c,s=35,zorder=4)
    axes[0].axvline(21,lw=1,ls=':',color='#555')
    decorate(axes[0],'Skill-S up to its stopping point','Cumulative candidate slots',sorted(set(xs))[::2])
    axes[0].set_ylabel('Best selection score')
    data=load(ROOT/'curves.json')
    for m in ('Skill-S','SkillOpt'):
        v=list(accumulate(data[m]['42'],max))
        axes[1].step(range(3,22,3),v,where='post',color=colors.get(m,"#8265a0"),label=m if m=='Skill-S' else 'SkillOpt fast',lw=1.8)
    vals=load(ROOT/'opt-full/frozen.json')['27']['scores']
    axes[1].step(range(3,28,3),list(accumulate(vals,max)),where='post',lw=1.8,color='#375399',label='SkillOpt fast + slow/meta')
    decorate(axes[1],'SkillOpt configuration check · seed 42','Cumulative candidate slots',[3,6,9,12,15,18,21,24,27])
    for a in axes:a.legend(frameon=False,fontsize=8.5)
    render(fig,'extended-search')
if __name__=='__main__':run()
