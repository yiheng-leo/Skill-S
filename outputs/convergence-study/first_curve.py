from figures import plt, np, ROOT, load, decorate, render
from itertools import accumulate
def run():
    x=list(range(3,22,3))
    fig,ax=plt.subplots(figsize=(6.8,3.8),layout='constrained')
    vals=[]
    for seed,col in zip((42,43,44),['#007d72','#aa542d','#76639a']):
        a=load(ROOT/'skills'/f'{seed}-sequential.json')
        y=list(accumulate([r['selection_mean'] for r in a['history'] if r['slot']==2],max));vals.append(y)
        ax.step(x,y,where='post',ls='--',c=col,lw=1.3,label=f'Seed {seed}');ax.scatter(x,y,c=col,s=11)
    arr=np.array(vals)
    mu=arr.mean(axis=0);sd=arr.std(axis=0,ddof=1)
    ax.fill_between(x,mu-sd,mu+sd,step='post',color='#1d4960',alpha=.09,lw=0)
    ax.step(x,mu,where='post',c='#163c52',lw=2.5,label='Mean of 3 runs')
    ax.set_ylabel('Best portfolio score on 36 selection cases')
    decorate(ax,'Skill-S training on three problem families','Cumulative skill evaluations',x)
    ax.legend(frameon=False,fontsize=8,loc='upper left',ncol=2)
    render(fig,'skill-s-training')
if __name__=='__main__':run()
