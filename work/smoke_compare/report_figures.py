"""Draw both scientific figures from real aggregated values. Requires matplotlib."""
import os
import tempfile
os.environ.setdefault('MPLCONFIGDIR', os.path.join(tempfile.gettempdir(),'smoke-compare-mpl'))
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
from pathlib import Path
from report_scores import GROUPS, METHODS, NCASES, PROBLEMS, read

PALETTE = {'Skill-S':'#006F70', 'AlgoEvo':'#AC4E22'}
MARKS = {'Skill-S':'o', 'AlgoEvo':'s'}
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10, 'axes.labelcolor':'#21363F',
  'xtick.color':'#344C57', 'ytick.color':'#344C57', 'text.color':'#21363F', 'axes.spines.top':False,
  'axes.spines.right':False, 'axes.spines.left':False, 'axes.edgecolor':'#BAC9CC'})


def array(seq):
    return np.asarray([np.nan if v is None else v for v in seq], dtype=float)


def setup(ax):
    ax.set_axisbelow(True)
    ax.tick_params(axis='both',length=0,pad=6)
    ax.grid(axis='y',color='#E1E8E8',linewidth=.7)
    ax.axhline(0,color='#778A8E',linewidth=.9,linestyle=(0,(3,3)),zorder=2)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
    ax.set_ylabel('Gap to reference (%)  ·  lower is better',labelpad=9,fontsize=10)


def title(fig, heading, sub):
    fig.text(.083,.93,heading,fontsize=17,weight='bold')
    fig.text(.084,.864,sub,fontsize=10,color='#50636B')


def draw(metrics, out):
    count=len(metrics['run_ids'])
    agg=metrics['aggregate']
    qualifier='independent searches' if count>1 else 'completed search'
    sub=f'Each point averages the best per-instance result from {count} {qualifier} per method.'
    fig,ax=plt.subplots(figsize=(12.5,5.4))
    fig.subplots_adjust(left=.083,bottom=.21,right=.975,top=.69)
    title(fig,'Scores on 320 held-out instances',sub)
    setup(ax)
    for j,(g,label) in enumerate(zip(GROUPS,['TSP · familiar','TSP · clustered','CVRP · familiar',
                                           'CVRP · tight capacity','Packing · transfer'],strict=True)):
        start=j*NCASES+1;end=(j+1)*NCASES
        if j%2==0:ax.axvspan(start-.5,end+.5,facecolor='#F2F6F6',zorder=0)
        if j:ax.axvline(start-.5,color='#BACBCD',linewidth=.75,zorder=1)
        ax.text((start+end)/2,1.027,label,transform=ax.get_xaxis_transform(),ha='center',fontsize=9)
        for m in METHODS:
            ax.plot(np.arange(start,end+1),array(metrics['overall'][m][g]),color=PALETTE[m],
                    label=m if j==0 else None,alpha=.86,marker=MARKS[m],markersize=2.3,
                    linewidth=1.05,markeredgewidth=0,zorder=3)
    ax.set_xlim(.5,NCASES*len(GROUPS)+.5)
    ax.set_xticks([1,32,64,96,128,160,192,224,256,288,320])
    ax.set_xlabel('Held-out instance, in saved order within each condition',labelpad=8)
    legend=ax.legend(loc='lower left',bbox_to_anchor=(0,1.10),ncol=2,frameon=False,borderaxespad=0)
    for line in legend.get_lines():line.set_linewidth(2.6)
    fig.text(.083,.058,'A break within a group marks a missing score. The horizontal order follows the saved cases.',
             fontsize=9,color='#475D66')
    fig.savefig(out/'smoke-compare-instances.png',dpi=220,facecolor='white')
    plt.close(fig)

    fig,ax=plt.subplots(figsize=(10,5.3))
    fig.subplots_adjust(left=.11,bottom=.21,right=.97,top=.73)
    title(fig,'Average score by problem','TSP and CVRP each average two equally sized test conditions. Packing is the transfer task.')
    setup(ax)
    xs=np.arange(len(PROBLEMS))
    for m in METHODS:
        family=array([agg[m]['problems'][problem] for problem in PROBLEMS])
        ax.plot(xs,family,color=PALETTE[m],marker=MARKS[m],markersize=6.5,
                linewidth=2,label=m,zorder=4)
        for j,f in enumerate(PROBLEMS):
            vals=[metrics['per_run'][rid][m]['problems'][f] for rid in metrics['run_ids']]
            for r,v in enumerate(vals):
                if v is not None:
                    offset=(r-(len(vals)-1)/2)*.040+(-.035 if m=='Skill-S' else .035)
                    ax.scatter(j+offset,v,color=PALETTE[m],s=19,marker=MARKS[m],alpha=.4,
                               linewidths=0,zorder=3)
    ax.set_xticks(xs,list(PROBLEMS));ax.set_xlim(-.36,2.36)
    ax.legend(loc='lower left',bbox_to_anchor=(0,1.02),ncol=2,frameon=False,borderaxespad=0)
    fig.text(.083,.075,'Large markers give the mean across searches. Small markers show individual searches.',fontsize=9,color='#475D66')
    fig.text(.083,.035,'A smaller spread between problem averages gives a flatter line. A lower gap gives a better result.',fontsize=9,color='#475D66')
    fig.savefig(out/'smoke-compare-problems.png',dpi=220,facecolor='white')
    plt.close(fig)


if __name__=='__main__':
    import sys
    draw(read(sys.argv[1]),Path(sys.argv[2]))
