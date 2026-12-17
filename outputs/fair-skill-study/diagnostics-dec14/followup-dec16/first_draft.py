"""Offline H1 vs H2 on all six matched confirmation pairs, never changes output text."""
from pathlib import Path
from statistics import fmean
import sys,os,csv
import trial as t, scoring
from trial import c,env,read,lock,HERE,metrics_abc as met
import numpy as np
ROOT=HERE/'first-draft'
KEYS=('set','fixed','gain','held_set','held_fixed','held_gain','failures','failed_programs')
def guard():
    if (ROOT/'STOP').exists():raise RuntimeError('Stopped')
    t.guard()
def first(r):
    programs={}
    for i,f in enumerate(met.F):
        drafts=r['trials'][f]
        assert len(drafts)==2
        def choose(v):
            return v['design'].count(-100),-fmean(v['design']),v['iteration']
        a,b=drafts
        assert (a['iteration'],b['iteration'])==(1,2)
        retained=min(drafts,key=choose)
        assert r['selected'][f]==retained['iteration'] and r['design'][i::3]==retained['design']
        def valid(d):
            return d['source']if max(d['design'])>-100 else ''
        assert r['sources'][f]==valid(retained)
        programs[f]=valid(a)
    return programs
def run(s):
    guard()
    base=t.home(s)
    report=read(base/'end.json')
    docs=read(base/'frozen.json')
    names=t.plan(s)
    refs,items=t.draw_keys(s,docs['docs'])
    assert report==dict(frozen=env.digest(docs),refs=refs)
    panel=t.panel(s)
    assert len(panel)==120 and all(v['family']==met.F[i//40] for i,v in enumerate(panel))
    pairs=[];programs=[];details=[]
    kept={}
    for name in names:
        x=np.full((2,3,3,120),np.nan)
        for i,block in enumerate(refs[name]):
            for j,tag in enumerate(block):
                guard()
                original=read(t.record(s,tag))
                previous=read(base/'scored'/(tag.replace('/','_')+'.json'))
                assert previous['implementation']==env.digest(original) and previous['panel']==env.digest(panel)
                assert items[tag][1]==original['skill']==docs['docs'][name][i]
                src=first(original)
                x[1,i,j]=previous['scores']
                if src==original['sources']:x[0,i,j]=x[1,i,j]
                else:
                    scores,errors=c.assess.score_draw(src,panel,env,output=HERE/'evaluation')
                    assert scores.count(-100)==len(errors) and len(scores)==120
                    x[0,i,j]=scores
                for k,f in enumerate(met.F):
                    idx=slice(k*40,(k+1)*40)
                    a,b=x[:,i,j,idx]
                    chosen=original['selected'][f]
                    if chosen==1 or src[f]==original['sources'][f]:assert np.array_equal(a,b)
                    delta=float(b.mean()-a.mean())
                    programs.append(dict(seed=s,method=name,slot=i+1,draw=j+1,problem=f,
                            draft=chosen,different=int(src[f]!=original['sources'][f]),
                            first=float(a.mean()),retained=float(b.mean()),difference=delta,
                            better=int(delta>met.EPS),worse=int(delta<-met.EPS),first_failed=int(min(a)==-100),retained_failed=int(min(b)==-100)))
                    details.append(dict(seed=s,method=name,slot=i+1,draw=j+1,problem=f,
                            **{f'test_{h+1:02d}':q for h,q in enumerate(a)}))
        assert np.isfinite(x).all()
        for n,score in enumerate(x,1):
            val,fams=met.evaluate(score,np.zeros((3,3,36)))
            u=dict(seed=s,method=name,depth=n,**{k:val[k] for k in KEYS},**{f+'_set':a[0]['set']for a,f in zip(fams,met.F)})
            if n==2:
                old=next(v for v in csv.DictReader((HERE/'tables/confirm_seeds.csv').open()) if v['method']==name and int(v['seed'])==s)
                for k in u:
                    if k not in ('seed','method','depth'):assert abs(u[k]-float(old[k]))<1e-7,k
            pairs.append(u)
        print(s,name,'test H1/H2 checked',flush=True)
    assert len(details)==108
    return pairs,programs,details
def check():
    # Existing frozen H2 trajectories test choice and source reconstruction.
    for s in t.DEV:
        for item in t.state(s,'set')['members'][:18]:
            for z in item['cache_tags']:
                v=read(t.record(s,z));first(v)
    print('Checked 108 archived two-draft runs. No models called.')
def report():
    rows=[];examples=[];scores=[]
    for s in t.CONF:
        a,b,q=run(s)
        rows+=a;examples+=b;scores+=q
    assert len(rows)==48
    idx={(v['seed'],v['method'],v['depth']):v for v in rows}
    contrasts=[]
    for name in t.plan(t.CONF[0]):
        for k in (*KEYS,*(f+'_set'for f in met.F)):
            delta=[idx[s,name,2][k]-idx[s,name,1][k]for s in t.CONF]
            contrasts.append(dict(method=name,metric=k,**met.paired(delta)))
    summary=list(scoring.subsets(rows,('method','depth')))
    for k,values in [('summary',summary),('seeds',rows),('programs',examples),('pairs',contrasts),('h1',scores)]:
        scoring.out('first_'+k,values)
    for v in summary:print(v['method'],v['depth'],round(v['set'],3),round(v['gain'],3))
if __name__=='__main__':
    os.umask(0o077)
    assert sys.argv[1] in ['check','seal','confirm']
    check()
    if sys.argv[1]!='check':
        ROOT.mkdir(exist_ok=True)
        c.inner.D=ROOT
        guard()
        stamp=dict(protocol=c.sha(HERE/'first-draft.md'),script=c.sha(Path(__file__)),parent=env.digest(t.verify()))
        if sys.argv[1]=='seal':lock(ROOT/'manifest.json',stamp)
        else:
            assert read(ROOT/'manifest.json')==stamp
            report()
