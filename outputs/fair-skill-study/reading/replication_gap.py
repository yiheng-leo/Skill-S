"""Cross-fit the identity of the best skill across independent code generations.
No paid calls. Does not execute generated programs or change training.
"""
import json,sys,os,itertools
from pathlib import Path
for v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):os.environ[v]='1'
import numpy as np
from statistics import fmean
from collections import defaultdict
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FAMILIES=('tsp','cvrp','bp')
def read(p):return json.loads(p.read_text())
def transform(rows):
    x=np.zeros((3,3,120));seen=set()
    for r in rows:
        q=r['slot'],r['rep']-1
        assert q not in seen
        seen.add(q);x[q]=r['scores']
    assert len(seen)==9 and np.all(np.isfinite(x))
    return x
def analyze(x):
    # x [skill,draw,case] within a family. Preserve label ties by fractional weight.
    if x.shape[-1]<1:return {}
    def policy(z):
        winning=np.isclose(z,z.max(0,keepdims=True),rtol=0,atol=1e-9)
        return winning/winning.sum(0,keepdims=True)
    table=x.mean(1);oracle=table.max(0).mean()
    single=table.mean(1).max()
    cross=[];other=[];train=[];base=[];keep=[]
    for j in range(x.shape[1]):
        a=np.delete(x,j,axis=1).mean(1);b=x[:,j]
        per_map=policy(a);fixed=policy(a.mean(1,keepdims=True))
        train.append(np.sum(a*(per_map-fixed),axis=0).mean())
        cross.append(np.sum(b*(per_map-fixed),axis=0).mean())
        other.append(np.sum(b*per_map,axis=0).mean())
        base.append(np.sum(b*fixed,axis=0).mean())
        keep.append(np.sum(per_map*np.isclose(b,b.max(0,keepdims=True),rtol=0,atol=1e-9),axis=0).mean())
    # Double-center within each draw to remove case difficulty + skill mean.
    u=x-x.mean(0,keepdims=True)-x.mean(2,keepdims=True)+x.mean((0,2),keepdims=True)
    obs=float(np.mean(u.mean(1)**2))
    stab=fmean(float(np.mean(u[:,i]*u[:,j])) for i,j in itertools.combinations(range(x.shape[1]),2))
    return dict(n=x.shape[-1],oracle=oracle,family=single,oracle_gain=oracle-single,
        gain_in=fmean(train),gain_new=fmean(cross),selected_new=fmean(other),family_new=fmean(base),
        retain_inc_ties=fmean(keep),interaction_sq=obs,signal_sq=stab)
def run(stage,arms):
    import hashlib
    aux=ROOT/'replication'/'confirmation' if stage.parent.name=='format-control' else stage
    panel=read(aux/('instances.json' if (aux/'instances.json').exists() else 'panel.json'))
    raw=read(stage/'scores.json')
    assert hashlib.sha256(json.dumps(panel,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==raw.get('panel_hash',raw.get('panel_sha'))
    data=raw['results']
    assert len(panel)==120
    out={}
    for seed in next(iter(data.values())):
        X={label:transform(data[key][seed]) for label,key in arms.items()}
        shared=np.logical_and.reduce([np.all(x>-100,axis=(0,1)) for x in X.values()])
        out[seed]={}
        for f in FAMILIES:
            mask=np.array([c['family']==f for c in panel]);assert mask.sum()==40
            out[seed][f]={}
            for style,subset in [('all',mask),('valid_only',mask&shared)]:
                out[seed][f][style]={label:analyze(x[:,:,subset]) for label,x in X.items()}
    return out
def summarize(blocks):
    out={}
    for style in ['all','valid_only']:
        out[style]={}
        for name in next(iter(blocks.values()))['tsp'][style]:
            out[style][name]={}
            for f in [*FAMILIES,'all']:
                rows=[row[g][style][name] for row in blocks.values() for g in FAMILIES if f in [g,'all'] and row[g][style][name]]
                if not rows:continue
                out[style][name][f]=dict(strata=len(rows),cases=sum(r['n']for r in rows),**{k:fmean(float(r[k]) for r in rows) for k in rows[0] if k!='n'})
    return out
def self_test():
    x=np.array([[[3,0,0]],[[0,3,0]],[[0,0,3]]],float).repeat(3,axis=1)
    y=analyze(x)
    assert y['oracle_gain']==2 and y['gain_new']==2 and y['interaction_sq']==y['signal_sq']
    z=x.copy()
    for k in range(3):z[:,k]=np.roll(x[:,k],k,axis=0)
    t=analyze(z)
    assert t['gain_new']<0 and t['signal_sq']<0 and abs(t['oracle_gain'])<1e-10
    u=analyze(np.ones((3,3,9)))
    assert u['gain_new']==0
if __name__=='__main__':
    self_test()
    plan={'past':[('confirmation',{'Skill-S':'Skill-S','SkillOpt':'SkillOpt'}),('format-control/confirmation',{'Skill-S':'original','SkillOpt':'native'})]}
    if '--new' in sys.argv:
        plan['matched']=[(f'neutral-study/cohort-{s}',{k:k for k in ['initial','skills','native','individual']}) for s in (301,401)]
        plan['rewrite']=[(f'free-study/cohort-{s}',{'free':'free'}) for s in (301,401)]
    for title,paths in plan.items():
        allrows={}
        for path,arms in paths:allrows.update(run(ROOT/path,arms))
        assert len(allrows)==6
        out=summarize(allrows)
        for style,meth in out.items():
            for k,vals in meth.items():
                for f,d in vals.items():
                    if f=='all' or style=='all':
                        print(title,style,k,f,d['cases'],*(round(d[n],3) for n in ['oracle','family','oracle_gain','gain_in','gain_new','selected_new','family_new','signal_sq','interaction_sq']))
        (HERE/(title+'-gap.json')).write_text(json.dumps(dict(methods=out,per_seed=allrows),default=float,indent=1))
