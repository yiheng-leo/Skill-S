"""The six P=3 histories. The same output can be extended when all six paths have a longer common prefix."""
from curve_plot import *
def make(cap):
    assert cap in [36,72,144]
    tab=get('paths'); seeds=[91501,91502,91503,91601,91602,91603]
    paths=components(tab,cap,seeds,['set'],'progress')
    labels=['Selection set score','New instances, same code','Gain on new instances']
    fig,axes=frame([], 'Skill-S across six training runs',6,
                   'Thin lines show individual seeds. The dark line is the mean. Shading covers ±1 sample SD across seeds.',labels)
    fig.text(.976,.917,f'{cap} opportunities per seed',ha='right',weight='bold',color=COL['set'],fontsize=12)
    x=np.arange(6,cap+1,6)
    series=[]
    for ax,key in zip(axes,['selection_set','progress_set','progress_gain']):
        vals=np.array([[float(r[key]) for r in paths['set',s]] for s in seeds])
        avg=vals.mean(0);sd=vals.std(axis=0,ddof=1)
        print(key,'start',round(avg[0],4),'end',round(avg[-1],4),'up',sum(vals[:,-1]>vals[:,0]+1e-8),'of 6')
        series.append((key,vals,avg))
        for j,y in enumerate(vals):
            ax.plot(x,y,color=('#9A6338' if j<3 else '#007F72'),lw=1,alpha=.62,zorder=2)
        ax.fill_between(x,avg-sd,avg+sd,color=COL['set'],alpha=.13,lw=0)
        ax.plot(x,avg,color='#163E73',lw=2.8,marker='o',ms=5,zorder=5,mec='white',mew=.65)
        ax.set_xticks(x if cap==36 else [6,18,36,54,72]if cap==72 else [6,36,72,108,144])
        ax.set_xlim(5,cap+max(3.85,cap/9))
        ax.annotate(f'{avg[-1]:.2f}',(x[-1],avg[-1]),xytext=(5,0),textcoords='offset points',
                    color='#163E73',va='center',ha='left',weight='bold',fontsize=10.5)
        lo,hi=ax.get_ylim()
        if lo<=0 and hi>0:ax.axhline(0,lw=.7,color='#869AAB',zorder=0)
    low=min(ax.get_ylim()[0] for ax in axes[:2]);high=max(ax.get_ylim()[1] for ax in axes[:2])
    for ax in axes[:2]:ax.set_ylim(low,high)
    fig.text(.017,.46,'Score (points)',rotation=90,ha='center',va='center',fontsize=11.2,color='#334D63')
    fig.text(.52,.104,'Cumulative skill evaluation opportunities',ha='center',fontsize=11.6,weight='bold')
    fig.text(.04,.035,'Brown    91501-91503',weight='bold',fontsize=10.4,color='#8F5427')
    fig.text(.21,.035,'Green    91601-91603',weight='bold',fontsize=10.4,color='#007366')
    fig.text(.976,.035,'Scores use three slots, including any repeated texts. No new code is sampled here.',ha='right',fontsize=10.4,color='#435B70')
    save(fig,OUT/'Skill-S-ABC-seeds.png')
if __name__=='__main__':make(int(sys.argv[1])if len(sys.argv)>1 else 144)
