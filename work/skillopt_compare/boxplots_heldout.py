"""Draw grouped box plots from the archived three-method case scores."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np

source = Path(__file__).resolve().parents[2] / 'runs/skillopt-compare/reports/three-way-metrics.json'
archive = json.loads(source.read_text())
out = Path(__file__).resolve().parents[2] / 'outputs'
colors = {'Skill-S':'#007477', 'AlgoEvo':'#bf632b', 'SkillOpt':'#7160ac'}
conditions = [('TSP · familiar',['tsp_id']), ('TSP · clustered',['tsp_ood']),
              ('CVRP · familiar',['cvrp_id']), ('CVRP · tight capacity',['cvrp_ood']),
              ('Packing · transfer',['bp_transfer'])]
tasks = [('TSP',['tsp_id','tsp_ood']),('CVRP',['cvrp_id','cvrp_ood']),('Bin packing',['bp_transfer'])]
assert len(archive['run_ids']) == 3
for groups, name in [(tasks,'tasks'),(conditions,'conditions')]:
    fig, ax = plt.subplots(figsize=(11,5.5))
    fig.subplots_adjust(left=.09,right=.985,top=.78,bottom=.21)
    x = np.arange(len(groups))
    for i,(method,color) in enumerate(colors.items()):
        values = []
        for label,keys in groups:
            data = [v for k in keys for v in archive['cases'][method][k]]
            assert len(data)==64*len(keys) and np.isfinite(data).all()
            values.append(data)
        ax.boxplot(values,positions=x+(i-1)*.23,widths=.19,patch_artist=True,manage_ticks=False,
                   boxprops=dict(facecolor=color,edgecolor=color,alpha=.85),
                   whiskerprops=dict(color=color),capprops=dict(color=color),
                   medianprops=dict(color='black',linewidth=1.8),
                   flierprops=dict(marker='o',markersize=3,markerfacecolor='none',markeredgecolor=color))
    ax.set_xticks(x,[f'{label}\n{64*len(keys)} instances' for label,keys in groups])
    ax.set_xlim(-.53,len(groups)-.47)
    ax.axhline(0,color='#60686c',ls='--',lw=.8,zorder=0)
    ax.set_axisbelow(True); ax.grid(axis='y',alpha=.17)
    ax.spines[['top','right']].set_visible(False)
    ax.set_ylabel('Gap to reference (%) · lower is better')
    fig.text(.09,.928,'Scores on 320 held-out instances',size=19,weight='bold')
    fig.legend(handles=[Patch(facecolor=c,label=m) for m,c in colors.items()],loc='upper left',
               bbox_to_anchor=(.08,.907),ncol=3,frameon=False)
    fig.text(.09,.066,'Each instance contributes one best-of-ten score, averaged across three training repetitions.',size=10)
    fig.text(.09,.029,'Boxes span the middle 50%. Black lines mark medians. Whiskers extend to the last observation within 1.5 IQR; circles show outliers.',size=9)
    for ext in ('png','pdf'):
        fig.savefig(out/f'heldout-boxplot-by-{name}.{ext}',dpi=190)
    plt.close(fig)
