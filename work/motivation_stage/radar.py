from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[2] / 'experiments/motivation'
rows = list(csv.DictReader((root / 'runs/round1/scores.csv').open()))
groups = [('3','0.03'),('3','0.07'),('10','0.07'),('10','0.03')]
angles = np.arange(4)*np.pi/2
fig,ax = plt.subplots(figsize=(7.8,6.6),subplot_kw={'projection':'polar'})
fig.subplots_adjust(top=.76,bottom=.17,left=.19,right=.81)
ax.set_theta_zero_location('N')
ax.set_theta_direction(-1)
ax.set_ylim(0,100)
ax.set_yticks([25,50,75,100],labels=['25','50','75','100%'])
ax.set_rlabel_position(35)
ax.tick_params(axis='y',labelsize=8)
ax.set_xticks(angles,labels=['3 clusters · tight','3 clusters · loose','10 clusters · loose','10 clusters · tight'])
ax.tick_params(axis='x',pad=12)
for skill,color,label,marker in [('A','#007875','A · nearest city','o'),('B','#b85026','B · detour-aware','s')]:
    scores=[]
    for k,s in groups:
        batch=[r for r in rows if (r['clusters'],r['sigma'])==(k,s)]
        assert len(batch)==32
        scores.append(np.mean([100*(1-float(r[skill])/float(r['C'])) for r in batch]))
    ax.plot([*angles,2*np.pi],[*scores,scores[0]],color=color,marker=marker,lw=2.4,label=label)
    ax.fill(angles,scores,color=color,alpha=.065)
    print(skill,np.round(scores,2))
ax.grid(color='#ccd1d4',lw=.7)
ax.spines['polar'].set_color('#b7c0c5')
fig.suptitle('A and B across four TSP map types',y=.95,fontsize=19,weight='bold')
fig.text(.5,.885,'Mean route reduction relative to C (%)  ·  farther out is better',ha='center')
fig.legend(loc='lower center',bbox_to_anchor=(.5,.061),ncol=2,frameon=False)
fig.text(.5,.04,'32 maps per axis. C visits cities in ID order. The two valid rounds gave identical routes.',ha='center',fontsize=9)
out=Path(__file__).resolve().parents[2]/'outputs'
for fmt in ('png','pdf'):
    fig.savefig(out/f'motivation-tsp-radar.{fmt}',dpi=180)
