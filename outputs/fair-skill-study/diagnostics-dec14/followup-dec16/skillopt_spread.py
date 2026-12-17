"""Three views of the six-seed comparison. Read saved tables only."""
import os,sys,csv,statistics as st
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent/'abc-dec15'/'tables'
OUT=HERE.parents[3]/'output'/'SkillOpt-seed-stability.png'
def rows(p):
    with p.open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
early=rows(HERE.parents[1]/'lace-rounds-v1'/'sets.csv')
data=rows(ROOT/'scores.csv')
replay=rows(ROOT/'transfer.csv')
old=sorted([(int(v['seed']),float(v['U']))for v in early if v['arm']=='native'])
all_scores=[old]+[sorted([(int(v['seed']),float(v['set']))for v in data if v['method']=='opt' and v['budget']==str(b)])for b in [36,72,144]]
assert all(len(x)==6 for x in all_scores)
assert abs(st.fmean(v for _,v in old)-9.27627327)<1e-7
pair={int(z['seed']):(float(z['train_matched_set']),float(z['fresh_matched_set']))for z in replay if z['method']=='opt'and z['budget']=='144'}
assert all(set(pair)==set(dict(v))for v in all_scores[1:])
evidence=[]
for (base,b),block in zip([('detailed',36),('simple',36),('simple',72),('simple',144)],all_scores):
    for s,v in block:
        a,c=pair[s]if b==144 else ('','')
        evidence.append(dict(start=base,opportunities=b,seed=s,final_set=v,selection_saved_one=a,selection_rewritten_one=c))
with (HERE/'tables/skillopt_stability.csv').open('w')as f:
    w=csv.DictWriter(f,list(evidence[0]));w.writeheader();w.writerows(evidence)
ink='#132E42';muted='#465E70';teal='#006A63';red='#B74911';line='#D8E3E9';pale='#F4F7F9'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'text.color':ink,'xtick.color':muted,'ytick.color':ink,'axes.edgecolor':line})
pdf=plt.figure(figsize=(15.5,12.1),facecolor='white')
fig,ext=pdf.subfigures(nrows=2,height_ratios=[7.35,4.75],hspace=0)
fig.text(.038,.919,'How much did SkillOpt vary across six seeds?',size=23,weight='bold',color=ink)
fig.text(.038,.868,'All runs returned three skills. Each panel answers a different question. Higher scores are better.',size=13,color=muted)
fig.add_artist(plt.Line2D([.038,.965],[.829,.829],color=line,lw=1.2))
a=fig.add_axes([.162,.286,.233,.394]);b=fig.add_axes([.617,.286,.278,.394])
def base_axes(x):
    for key in ('top','right','left'):x.spines[key].set_visible(False)
    x.set_axisbelow(True)
    x.grid(axis='x',color=line,lw=.8)
    x.tick_params(axis='both',which='both',length=0,pad=7,labelsize=11)
for ax in (a,b):base_axes(ax)
fig.text(.039,.763,'A   Final Set score on 120 test cases',size=15.4,weight='bold')
fig.text(.039,.718,'Each dot is one seed. The diamond is the mean.',size=11.3,color=muted)
fig.text(.531,.763,'B   Same skills, same 36 selection cases',size=15.4,weight='bold')
fig.text(.531,.718,'At 144 evaluations, new programs scored lower on average in every seed.',size=10.8,color=muted)
fig.add_artist(plt.Line2D([.51,.51],[.20,.79],color=line,lw=1.0))
a.set_xlim(-9.8,11.4);a.set_xticks([-8,-4,0,4,8]);a.set_ylim(-.51,3.58)
a.set_yticks([3,2,1,0]);a.set_yticklabels(['Detailed  ·  36','Simple  ·  36','Simple  ·  72','Simple  ·  144'])
a.axvline(0,color='#78919F',lw=1.05)
a.axhline(2.5,xmin=-.46,xmax=1.4,color=line,ls=(0,(3,3)),clip_on=False)
a.text(1.22,1.005,'Mean  ±  SD',transform=a.transAxes,ha='center',va='bottom',fontsize=10.5,color=muted,weight='bold')
for y,block in zip([3,2,1,0],all_scores):
    vs=sorted(v for s,v in block);avg=st.fmean(vs);sd=st.stdev(vs)
    color=teal if y==3 else red
    a.plot([min(vs),max(vs)],[y,y],color=color,alpha=.42,lw=1.55,zorder=2)
    # Displace only vertically so equal scores stay visible. Align clusters with slot above/below the mean.
    placed=[]
    for v in vs:
        skip=abs(v-avg)<.7
        for shift in ([.15,-.15,.295,-.295,.44,-.44] if y==3 else [0,.152,-.152,.304,-.304,.449,-.449]):
            if skip and not shift:continue
            if all(abs(px-v)>.65 or abs(py-shift)>.14 for px,py in placed):break
        placed.append((v,shift))
        a.scatter(v,y+shift,s=33 if y==3 else 42,facecolor=color,edgecolor='white',lw=.75,zorder=3)
    a.scatter(avg,y,s=68,marker='D',facecolor=ink,edgecolor='white',lw=1,zorder=4)
    a.text(1.22,y,f'{avg:.2f} ± {sd:.2f}',transform=a.get_yaxis_transform(),va='center',ha='center',size=11.3,weight='bold')
a.set_xlabel('Final Set score  ·  0 matches the reference',fontsize=11.1,color=muted,labelpad=10)
b.set_xlim(-.75,12.35);b.set_xticks(range(0,12,2));b.set_ylim(-.55,5.55)
b.set_yticks(list(range(5,-1,-1)));b.set_yticklabels([str(v)for v in sorted(pair)])
b.text(1.10,1.005,'Change',transform=b.transAxes,ha='center',va='bottom',color=muted,size=10.5,weight='bold')
for y,s in zip(range(5,-1,-1),sorted(pair)):
    saved,rewritten=pair[s];assert saved>rewritten
    b.plot([rewritten,saved],[y,y],lw=1.7,color='#8BA3B0',zorder=1)
    b.scatter(rewritten,y,s=55,color=red,edgecolor='white',lw=.65,zorder=2)
    b.scatter(saved,y,s=59,color=teal,marker='s',edgecolor='white',lw=.7,zorder=2)
    b.text(rewritten-.28,y,f'{rewritten:.2f}',ha='right',va='center',color=red,fontsize=10.5,bbox=dict(facecolor='white',pad=.15,edgecolor='none'))
    b.text(saved+.28,y,f'{saved:.2f}',ha='left',va='center',color=teal,fontsize=10.5,bbox=dict(facecolor='white',pad=.15,edgecolor='none'))
    b.text(1.10,y,f'−{saved-rewritten:.2f}',transform=b.get_yaxis_transform(),ha='center',va='center',weight='bold')
b.scatter([],[],s=57,color=teal,marker='s',label='Saved program')
b.scatter([],[],s=57,color=red,label='New program from the same skill')
b.legend(loc='upper center',bbox_to_anchor=(.49,-.112),frameon=False,ncol=2,fontsize=10.7,handletextpad=.4,columnspacing=1.4)
fig.add_artist(plt.Line2D([.038,.965],[.165,.165],color=line,lw=1.2))
fig.text(.038,.112,'A   Different starts used different seeds and cases. Simple rows share the same six seeds and test cases. SD measures the spread across seeds.',size=10.8,color=muted)
fig.text(.038,.065,'B   We compare one program per skill and average all 27 possible new trios. Saved programs had already helped their skills pass selection.',size=10.8,color=muted)
ext.add_artist(plt.Line2D([.038,.965],[.991,.991],color=line,lw=1.2))
ext.text(.039,.89,'C   Can clearer coding instructions make SkillOpt more consistent?',size=15.4,weight='bold')
ext.text(.039,.808,'Same six trained sets from Simple · 36, same 120 test cases. Only the agent writing the Python code received the extra task details.',size=11.3,color=muted)
checks=rows(HERE/'tables'/'paired_seeds.csv')
record={(int(r['seed']),r['condition']):r for r in checks}
assert len(record)==len(checks)==12
for j,(field,caption) in enumerate([('old_set','First check · separate batches'),('set','Recheck · alternating instructions')]):
    off=j*.49
    ext.text(.04+off,.694,caption,size=12.0,weight='bold')
    ax=ext.add_axes([.094+off,.231,.286,.405])
    base_axes(ax)
    ax.set_ylim(-.48,5.48)
    ax.set_yticks(range(5,-1,-1))
    ax.set_yticklabels([str(k) for k in sorted(pair)])
    ax.axvline(0,color='#78919F',lw=1.05)
    ax.set_xlim(-8.3,6.25)
    ax.set_xticks(range(-8,7,2))
    v=np.array([[float(record[s,c][field])for c in ('original','clarified')] for s in sorted(pair)])
    for y,(orig,new) in zip(range(5,-1,-1),v):
        ax.plot([orig,new],[y,y],lw=1.65,color='#889EAF',zorder=2)
        ax.scatter(orig,y,s=48,color=red,edgecolor='white',lw=.65,zorder=3)
        ax.scatter(new,y,s=45,marker='D',color='#186693',edgecolor='white',lw=.72,zorder=4)
        ax.text(1.14,y,f'{new-orig:+.2f}',transform=ax.get_yaxis_transform(),ha='center',va='center',weight='bold',size=10.8)
    ax.text(1.14,1.01,'Change',transform=ax.transAxes,ha='center',va='bottom',size=10.5,weight='bold',color=muted)
    for h,(label,color) in enumerate([('●  Original',red),('◆  Clearer','#186693')]):
        ext.text(.04+off+h*.218,.096,f'{label}    {v[:,h].mean():.2f} ± {v[:,h].std(ddof=1):.2f}',size=11.3,weight='bold',color=color)
ext.add_artist(plt.Line2D([.51,.51],[.075,.735],color=line,lw=1.0))
ext.text(.039,.02,'Each row connects two Set scores for one seed. Values below the plots show the mean ± SD across seeds. Neither check retrained the skills.',size=10.8,color=muted)
pdf.savefig(OUT,dpi=153,facecolor='white')
plt.close(pdf)
print(OUT.name,OUT.stat().st_size)
