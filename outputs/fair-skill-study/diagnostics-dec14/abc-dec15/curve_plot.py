"""Produce the plots from the locked numerical tables, using the macOS matplotlib runtime."""
from pathlib import Path
import os,csv,math,sys,tempfile,io
HERE=Path(__file__).resolve().parent
HOME=HERE.parents[3]
TMP=HOME/'tmp'/'pdfs'/'skill-s-abc'
TMP.mkdir(exist_ok=True,parents=True)
OUT=HOME/'output'
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[key]='1'
os.environ['MPLCONFIGDIR']=str(TMP/'mpl')
os.environ['MPLBACKEND']='Agg'
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator,FixedLocator,NullLocator,FuncFormatter
import numpy as np
from statistics import fmean
mpl.rcParams.update({'font.family':'Arial','font.size':11,'axes.spines.top':False,'axes.spines.right':False,
    'axes.spines.left':False,'axes.spines.bottom':True,'axes.edgecolor':'#B6C5D1','axes.linewidth':.8,
    'xtick.color':'#334d63','ytick.color':'#334d63','xtick.major.size':3,'ytick.major.size':0,
    'axes.labelcolor':'#334d63','axes.titlecolor':'#132F46','text.color':'#18354D','savefig.facecolor':'white',
    'savefig.dpi':170,'lines.solid_capstyle':'round','axes.unicode_minus':True})
COL={'set':'#1463AF','opt':'#CC5814','wide':'#427C6A','random':'#8E659E','match':'#096F65','top':'#BD5423'}
LABEL={'set':'Skill-S','opt':'SkillOpt','wide':'Skill-S (P = 6)','random':'Independent proposals','match':'Complementary choice','top':'Individual top 3'}
M={'set':'o','opt':'s','wide':'^','random':'P','match':'o','top':'s'}
names=('TSP','CVRP','Online bin packing')
F=('tsp','cvrp','bp')
def get(tab):
    with (HERE/'tables'/(tab+'.csv')).open()as f:return list(csv.DictReader(f))
def clean(v):
    if abs(v)<1e-9:return '0'
    return f'{v:.2f}'.rstrip('0').rstrip('.').replace('-','−')
def save(fig,path):
    path.parent.mkdir(exist_ok=True,parents=True)
    buf=io.BytesIO()
    fig.savefig(buf,format='png',dpi=168,facecolor='white')
    path.write_bytes(buf.getvalue());plt.close(fig)
def components(tab,cap,seeds,arms,by):
    paths={}
    for k in arms:
        for s in seeds:
            group=[r for r in tab if r['method']==k and int(r['seed'])==s and
                    (int(r['horizon'])==cap if k=='opt' else int(r['budget'])<=cap)]
            group.sort(key=lambda r:int(r['budget']))
            assert len(group)==cap//6 and all(int(r['budget'])==6*(i+1) for i,r in enumerate(group))
            assert all(r[by+'_set']!=''for r in group)
            paths[k,s]=group
    return paths
def axis(ax):
    ax.set_axisbelow(True)
    ax.grid(True,axis='y',color='#DDE5EB',lw=.7)
    ax.yaxis.set_major_locator(MaxNLocator(5,min_n_ticks=4,steps=[1,1.5,2,2.5,3,4,5,6,8,10]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:clean(x)))
    ax.tick_params(axis='y',pad=6)
    ax.tick_params(axis='x',pad=5)
    ax.margins(y=.10,x=.02)
def frame(arms,title,n,desc,labels):
    fig,axes=plt.subplots(1,len(labels),figsize=(14,4.72))
    fig.subplots_adjust(left=.064,right=.977,top=.719,bottom=.211,wspace=.224)
    fig.text(.039,.908,title,weight='bold',fontsize=18.6,color='#122D40')
    fig.text(.039,.827,desc,fontsize=11.6,color='#445D71')
    handles=[Line2D([],[],marker=M[k],color=COL[k],lw=2.1,ms=5,label=LABEL[k])for k in arms]
    if handles:fig.legend(handles=handles,loc='center right',ncol=len(handles),frameon=False,
        bbox_to_anchor=(.98,.92),columnspacing=1.7,handlelength=1.9,fontsize=12)
    for ax,title in zip(axes,labels):
        axis(ax)
        ax.set_title(title,weight='bold',loc='left',fontsize=13,pad=8)
    return fig,axes
def last_score(hist,cost):
    # Timing convention is LAST complete budget point, with no extrapolation.
    z=np.searchsorted(hist,cost,side='right')-1
    assert z.min()>=0 and z.max()<len(hist) and cost.max()<=hist[-1]+1.e-8
    return z
def path_plot(tab,cap,seeds,out,tokens=False,part='selection',arms=('set','opt'),overall=False):
    paths=components(tab,cap,seeds,arms,part)
    n=len(seeds);assert n>=2
    metric='Selection set score' if part=='selection' else 'New maps with the training code'
    desc=f'{n} paired seeds     /     Mean and ±1 sample SD across seeds     /     '+('12 selection instances per problem' if part=='selection' else '40 independent instances per problem')
    title=metric+' by '+('training tokens'if tokens else 'evaluation budget')
    fields=[part+'_'+f+'_set'for f in F]
    labels=names
    if overall:
        fields=['selection_set','progress_set','progress_gain']
        labels=('Selection set score','New maps, same code','Gain on new maps')
        title='How much transfers to new maps?'
        desc=f'{n} paired seeds     /     Mean and ±1 sample SD across seeds     /     All three problems weighted equally'
    fig,axes=frame(arms,title,n,desc,labels)
    for index,(ax,key)in enumerate(zip(axes,fields)):
        for i,k in enumerate(arms):
            vals=np.array([[float(r[key]) for r in paths[k,s]] for s in seeds])
            if tokens:
                xx=np.array([[int(r['train_tokens'])/1e6 for r in paths[k,s]]for s in seeds])
                assert np.all(np.diff(xx,axis=1)>0)
                grid=np.unique(xx.ravel())
                grid=grid[(grid>=xx[:,0].max())&(grid<=xx[:,-1].min())]
                assert len(grid)>0
                for x,y in zip(xx,vals):
                    ax.step(x,y,where='post',color=COL[k],lw=.6,alpha=.30,zorder=1)
                z=np.array([y[last_score(x,grid)]for x,y in zip(xx,vals)])
                avg=z.mean(axis=0);dev=z.std(axis=0,ddof=1)
                ax.fill_between(grid,avg-dev,avg+dev,step='post',color=COL[k],lw=0,alpha=.14)
                ax.step(grid,avg,where='post',color=COL[k],lw=2.05,zorder=4-i)
                for j in (0,-1):ax.plot(grid[j],avg[j],M[k],ms=4,mec='white',mew=.4,color=COL[k],zorder=6)
            else:
                xx=np.arange(6,cap+1,6)
                avg=vals.mean(axis=0);dev=vals.std(axis=0,ddof=1)
                ax.fill_between(xx,avg-dev,avg+dev,color=COL[k],alpha=.145,lw=0)
                ax.plot(xx,avg,color=COL[k],lw=2.2,marker=M[k],ms=4,markevery=1,mec='white',mew=.5,zorder=5-i)
        if tokens:
            ax.set_xscale('log')
            ticks=[.03,.1,.3,1,3,10]
            ax.set_xticks(ticks,[clean(t)for t in ticks])
            ax.xaxis.set_minor_locator(NullLocator())
            all_x=[int(r['train_tokens'])/1e6 for lst in paths.values()for r in lst]
            ax.set_xlim(min(all_x)*.85,max(all_x)*1.10)
        else:
            ax.set_xlim(4,cap+2)
            ax.set_xticks([6,18,36]if cap==36 else [6,18,36,54,72] if cap==72 else [6,36,72,108,144])
        lo,hi=ax.get_ylim()
        if (hi-lo)<.25:ax.set_ylim((lo+hi)/2-.15,(lo+hi)/2+.15)
        if lo<0 and hi>0:ax.axhline(0,lw=.7,color='#869AAB',zorder=0)
    fig.text(.017,.46,'Score (points)',rotation=90,ha='center',va='center',fontsize=11.3,color='#334D63')
    fig.text(.52,.102,('Cumulative training tokens (millions, log scale)' if tokens else 'Cumulative skill evaluation opportunities'),ha='center',fontsize=11.6,weight='bold')
    note='Thin lines show seeds. Thick steps use the latest complete checkpoint where all seeds are observed.'if tokens else 'Each point uses the current retained set. Higher is better. No smoothing or running maximum.'
    fig.text(.52,.034,note,ha='center',fontsize=10.4,color='#4C6271')
    save(fig,out)
def paired_plot(rows,caps,seeds,dest):
    n=len(seeds)
    desc=f'{n} paired seeds     /     Small points show one paired difference per seed     /     Diamond shows the mean'
    fig,axes=frame([],'Fresh code on 120 unseen instances',n,desc,['Set score','Gain','Gain on a third draw'])
    for ax,metric in zip(axes,('set','gain','held_gain')):
        for j,b in enumerate(caps):
            z=[next(float(r['d_'+metric])for r in rows if r['first']=='set'and r['second']=='opt'and int(r['seed'])==s and int(r['budget'])==b)for s in seeds]
            ax.scatter(np.linspace(j-.16,j+.16,n),z,s=23,color=[COL['set']if v>0 else COL['opt'] if v<0 else '#8494A1'for v in z],alpha=.8,zorder=4)
            ax.scatter([j],[fmean(z)],s=62,color='#172F42',marker='D',edgecolors='white',linewidths=.85,zorder=6)
        ax.axhline(0,lw=1.15,color='#607788')
        ax.set_xticks(range(len(caps)),caps)
        ax.set_xlim(-.45,len(caps)-.55)
    fig.text(.017,.46,'Skill-S minus SkillOpt',rotation=90,ha='center',va='center',fontsize=11.3,color='#334D63')
    fig.text(.52,.102,'Skill evaluation opportunities',ha='center',fontsize=11.6,weight='bold')
    fig.text(.52,.034,'Above zero favors Skill-S. Below zero favors SkillOpt. The same panel is used at each budget.',ha='center',fontsize=10.4,color='#4C6271')
    save(fig,dest)
def draw(dev):
    tab=get('paths')
    cap=72 if dev else 144
    seeds=[91501,91502,91503]+([]if dev else [91601,91602,91603])
    for tag,kw in [('curves',{}),('tokens',{'tokens':True})]:
        path=(TMP if dev else OUT)/f'Skill-S-ABC-{tag}.png'
        path_plot(tab,cap,seeds,path,**kw)
    if all(r['progress_set'] for r in tab if int(r['seed'])in seeds and int(r['horizon'])<=cap):
        path_plot(tab,cap,seeds,TMP/'frozen.png',part='progress',overall=True)
    if not dev:
        paired_plot(get('differences'),[36,72,144],seeds,TMP/'held.png')
        path_plot(tab,cap,seeds,TMP/'controls.png',arms=('set','wide','random'),overall=True)
    print('All charts ready in',TMP if dev else OUT)
if __name__=='__main__':draw('--preview'in sys.argv)
