"""Recreate the scores and figure from saved logs. This never calls a model."""
from pathlib import Path
import csv, json, math, statistics as st, sys
from collections import Counter

ROOT=Path(__file__).resolve().parent
names={'tsp':'TSP','cvrp':'CVRP','bp':'Bin packing'}
def load(f):
    return json.loads((ROOT/(f+'.json')).read_text())

def check(z):
    assert 1<=len(z)<=100
    for i,r in enumerate(z):
        assert r['h']==i+1
        assert r['parent']==(z[i-1]['kept'] if i else None)
        assert len(r['design'])==28 and len(r['current_selection'])==12
        rank=lambda k:(z[k]['design'].count(-100),-st.mean(z[k]['design']),k)
        assert r['kept']==min(range(i+1),key=rank)+1
        assert r['selection']==z[r['kept']-1]['current_selection']

def table(f,z):
    # H0 is a named zero-score comparison point, outside the model search.
    yield [f,0,'reference','','',0,0,'','',0,0,'','']
    for r in z:
        top=z[r['kept']-1]
        yield [f,r['h'],'draft',r['parent'] or '',r['kept'],
               st.mean(r['design']),st.mean(r['current_selection']),
               r['design'].count(-100),r['current_selection'].count(-100),
               st.mean(top['design']),st.mean(r['selection']),
               top['design'].count(-100),r['selection'].count(-100)]

def summarize(f,z):
    valid=[r for r in z if -100 not in r['design']]
    distinct=lambda q:len({tuple(round(v,8) for v in r['design']) for r in q})
    print(f,'through',len(z),'fully valid',len(valid),'distinct valid training vectors',distinct(valid),
          'unique source strings',len({r['source'] for r in z}))
    print('  failed training drafts',[(r['h'],r['design'].count(-100)) for r in z if -100 in r['design']])
    print('  most frequent parent',Counter(r['parent'] for r in z if r['parent']).most_common(3))
    print('  kept H / training / unseen',[(r['h'],round(st.mean(r['design']),3),round(st.mean(r['selection']),3))
           for r in z if r['h']==r['kept']])
    print('  H / new training / new unseen / kept H / kept unseen')
    for row in table(f,z):
        if row[1] in [1,2,5,10,20,50,100]:
            print(' ',row[1],*(round(v,3) for v in row[5:7]),row[4],round(row[10],3))
    if len(z)>=20:
        dif=[a-b for a,b in zip(z[-1]['selection'],z[19]['selection'])]
        print('  since H20, unseen gain',round(st.mean(dif),3),'wins/ties/losses',
              [sum(x>1e-9 for x in dif),sum(abs(x)<=1e-9 for x in dif),sum(x< -1e-9 for x in dif)])

def save_csv(Z):
    with (ROOT/'scores.csv').open('w',newline='') as out:
        csvout=csv.writer(out)
        csvout.writerow(('problem','H','type','edited_H','retained_H','draft_28','draft_12',
            'draft_failures_28','draft_failures_12','retained_28','retained_12',
            'retained_failures_28','retained_failures_12'))
        for f,z in Z.items():
            csvout.writerows(table(f,z))

def draw(Z):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter,MaxNLocator
    import numpy as np
    navy='#142F43'; blue='#396DAF'; green='#047960'; trained='#AC5E12'
    grey='#53697B'; red='#B63A39'; grid='#DBE5EC'
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'axes.unicode_minus':True})
    fig,axs=plt.subplots(3,2,figsize=(13.5,9.4),dpi=151,facecolor='white')
    fig.subplots_adjust(left=.083,right=.968,bottom=.138,top=.780,hspace=.55,wspace=.22)
    fig.text(.043,.946,'How the heuristic changes over 100 drafts',size=22,color=navy,weight='bold')
    fig.text(.044,.904,'Simple skill   /   Seed 91406   /   Each new draft revises the best so far on the 28 training instances.',
             size=12.6,color=grey)
    fig.text(.044,.848,'New draft',color=blue,size=16,weight='bold')
    fig.text(.044,.817,'Mean score on 28 training instances',color=grey,size=12.2)
    fig.text(.548,.848,'Heuristic we would keep',color=green,size=16,weight='bold')
    fig.text(.548,.817,'━━   12 unseen instances',color=green,size=12.1)
    fig.text(.758,.817,'– – –   28 training instances',color=trained,size=12.1)
    def number(v):
        if abs(v)<.00001: return '0'
        return ('%+.3g'%v).replace('-','−')
    def two(v):
        if abs(v)<.00001:return '0.00'
        return ('%+.2f'%v).replace('-','−')
    for i,(f,z) in enumerate(Z.items()):
        for col,ax in enumerate(axs[i]):
            t='design' if not col else 'selection'
            color=blue if col==0 else green
            scores=np.array([st.mean(r[t]) if -100 not in r[t] else np.nan for r in z])
            H=np.arange(1,len(z)+1)
            good=np.isfinite(scores)
            vals=[*scores[good],0.]
            if col:
                retained=[z[r['kept']-1]['design'] for r in z]
                fitted=np.array([st.mean(q) if -100 not in q else np.nan for q in retained])
                vals.extend(fitted[np.isfinite(fitted)])
            lo,hi=min(vals),max(vals)
            span=max(1,hi-lo)
            if hi-lo<1:
                mid=(hi+lo)/2
                lo,hi=mid-.5,mid+.5
            ax.set_ylim(lo-.12*span,hi+.17*span)
            ax.set_xlim(-1,102)
            ax.set_axisbelow(True)
            ax.set_xticks([0,20,40,60,80,100])
            ax.set_xticklabels(['H0','20','40','60','80','100'])
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5,steps=[1,2,2.5,5,10]))
            ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:number(x)))
            ax.tick_params(axis='y',length=0,pad=6,labelsize=10.6,labelcolor=grey)
            ax.tick_params(axis='x',length=0,pad=12,labelsize=10.6,labelcolor=grey)
            for edge in ax.spines.values():edge.set_visible(False)
            ax.grid(axis='y',lw=.8,color=grid)
            ax.axhline(0,color='#829BAD',lw=1.05,ls=(0,(4,3)))
            ax.axvline(20,color='#92A6B7',lw=1.0,ls=(0,(2,3)))
            if col==0:
                ax.plot(H,scores,color=color,lw=1.38,alpha=.93,marker='o',ms=3.0,mew=0,zorder=3)
            else:
                ax.step(H,scores,where='post',color=color,lw=2.35,zorder=3)
                ax.step(H,fitted,where='post',color=trained,lw=1.55,ls=(0,(4,3)),zorder=4)
                new=[n for n,r in enumerate(z) if good[n] and r['kept']==r['h']]
                ax.scatter(H[new],scores[new],s=34,facecolors=color,edgecolors='white',linewidths=.9,zorder=4)
                if good[-1]:
                    ax.scatter(H[-1],scores[-1],s=34,color=color,zorder=4)
            ax.plot(0,0,marker='o',mfc='white',mec=grey,mew=1.25,ms=5.8,zorder=5)
            if not np.all(good):
                xf=H[~good]
                ax.plot(xf,[-.038]*len(xf),marker='x',ls='none',c=red,ms=4.75,mew=1.25,
                        transform=ax.get_xaxis_transform(),clip_on=False,zorder=5)
            ax.set_title(names[f],loc='left',fontsize=12.8,fontweight='bold',pad=7,color=navy)
            if len(z)>=20:
                def fmt(h):
                    return two(scores[h-1]) if good[h-1] else 'failed'
                txt=('Unseen   ' if col else '')+f'H20  {fmt(20)}     →     H{len(z)}  {fmt(len(z))}'
                ax.set_title(txt,loc='right',fontsize=11.7,pad=7,color=color,weight='medium')
    fig.text(.043,.067,'H0 = reference score (0). Higher is better. Each dot on the right marks a change in the kept heuristic or the endpoint.',
             color=grey,fontsize=11.1)
    fig.text(.043,.034,'×',color=red,fontsize=14,weight='bold')
    fig.text(.059,.035,'At least one instance failed. The CSV keeps the −100 penalty per failed instance. Each panel uses its own scale.',
             fontsize=11.1,color=grey)
    fig.savefig(ROOT/'h0-h100.png',dpi=151,facecolor='white')
    plt.close(fig)

if __name__=='__main__':
    Z={f:load(f) for f in names}
    for f,z in Z.items():
        check(z)
        summarize(f,z)
    if '--final' in sys.argv:
        assert load('complete')['calls']==300 and all(len(z)==100 for z in Z.values())
        save_csv(Z)
        draw(Z)
