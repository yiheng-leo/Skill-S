"""Render the two frozen-portfolio comparison figures from the saved case scores."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'smoke_compare'))
from report_figures import plt, np, array, setup, title
from report_scores import GROUPS, PROBLEMS, NCASES, read

STYLES = {'Skill-S': ('#006F70','o','-'), 'AlgoEvo': ('#AA4C20','s','--'),
          'SkillOpt': ('#6753A6','^','-.')}
LABELS = ['TSP · familiar','TSP · clustered','CVRP · familiar','CVRP · tight capacity','Packing · transfer']


def draw(scores, directory):
    fig, ax = plt.subplots(figsize=(12.5,5.7))
    fig.subplots_adjust(left=.083,right=.974,bottom=.20,top=.68)
    n = len(scores['run_ids'])
    title(fig, 'Scores on 320 held-out instances',
          f'{n} of 3 paired training repetitions. Each point averages the per-instance best-of-ten scores.')
    setup(ax)
    for j, (group, label) in enumerate(zip(GROUPS,LABELS,strict=True)):
        start = 1+j*NCASES
        end = start+NCASES-1
        if j % 2: ax.axvspan(start-.5,end+.5,color='#F3F6F6',zorder=0)
        if j: ax.axvline(start-.5,color='#BBC7C9',linewidth=.8)
        ax.text((start+end)/2,1.04,label,transform=ax.get_xaxis_transform(),ha='center',fontsize=9.5)
        for method,(color,marker,line) in STYLES.items():
            ax.plot(np.arange(start,end+1),array(scores['cases'][method][group]),color=color,
                    linestyle=line,marker=marker,markersize=2.2,linewidth=1,alpha=.87,
                    label=method if j==0 else None)
    ax.set_xlim(.5,320.5)
    ax.set_xticks([1,32,64,96,128,160,192,224,256,288,320])
    ax.set_xlabel('Test instance in saved order',labelpad=8)
    ax.legend(loc='lower left',bbox_to_anchor=(0,1.12),ncol=3,frameon=False,borderaxespad=0)
    fig.text(.083,.055,'Zero equals the reference. A missing score breaks the line within a group.',fontsize=9)
    fig.savefig(directory/'by-instance.png',dpi=220,facecolor='white'); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10,5.45))
    fig.subplots_adjust(left=.105,right=.97,bottom=.20,top=.72)
    title(fig,'Average score by problem','Routing averages include familiar and shifted cases. Packing measures transfer to a new task.')
    setup(ax)
    xs=np.arange(3)
    for m,(method,(color,marker,line)) in enumerate(STYLES.items()):
        family_avg=scores['aggregate'][method]['problems']
        ax.plot(xs,array([family_avg[f] for f in PROBLEMS]),color=color,marker=marker,
                linestyle=line,markersize=7,linewidth=2,label=method)
        for i,rid in enumerate(scores['run_ids']):
            values=scores['per_run'][rid][method]['problems']
            offset=(m-1)*.045+(i-(n-1)/2)*.012
            ax.scatter(xs+offset,array([values[f] for f in PROBLEMS]),s=16,marker=marker,color=color,alpha=.35)
    ax.set_xticks(xs,list(PROBLEMS)); ax.set_xlim(-.35,2.35)
    ax.legend(loc='lower left',bbox_to_anchor=(0,1.01),ncol=3,frameon=False,borderaxespad=0)
    fig.text(.083,.06,'Large markers show the mean. Small markers show the individual repetitions.',fontsize=9)
    fig.savefig(directory/'by-problem.png',dpi=220,facecolor='white'); plt.close(fig)


if __name__ == '__main__':
    draw(read(sys.argv[1]), Path(sys.argv[2]))
