"""Offline decision-agreement probe. Read-only with respect to training and scoring inputs."""
from collections import Counter
from types import SimpleNamespace
from statistics import fmean
from functools import lru_cache
import sys,itertools,math,os,time
import trial as t
from trial import HERE,c,env,read,write,lock,st
import scoring,readout
from pathlib import Path
import numpy as np
root=HERE/'behavior'
# This string runs only in WASI with the standard project evaluator.
HARNESS=Path(env.evaluation.__file__).read_text()+"""
import sys,json
source,cases=json.loads(sys.argv[1])
rows=[]
for case in cases:
    actions=[]
    fam=case['family']
    try:
        scope={"__name__":"candidate"}
        exec(compile(source,'<heuristic>','exec'),scope)
        candidate=scope[ENTRY[fam]]
        def runner(*args):
            val=candidate(*args)
            if fam=='bp':
                scores=tuple(float(x)for x in val)
                if len(scores)!=len(args[1]) or not all(map(math.isfinite,scores)):
                    raise ValueError("bad scores")
                val=max(range(len(scores)),key=scores.__getitem__)
            else:
                if isinstance(val,bool): raise ValueError("expected a node")
                val=index(val)
            actions.append(val)
            return REFERENCES[fam](*args)
        objective(case,runner)
        rows.append(dict(actions=actions))
    except Exception as exc:
        rows.append(dict(error=type(exc).__name__))
print(json.dumps({"rows":rows}))
"""
@lru_cache(None)
def paths(stage):
    cases=c.panel() if stage=='abc' else t.panel(t.CONF[0])
    assert len(cases)==120
    return cases
def host(case):
    legal=[]
    fam=case['family']
    def ref(*args):
        if fam=='bp': mapping=dict(enumerate(args[1]))
        else:
            mapping={v:v for v in args[2]}
            if fam=='cvrp'and args[0]!=0:mapping[0]=0
        assert mapping
        legal.append(mapping)
        return env.evaluation.REFERENCES[fam](*args)
    a=env.evaluation.objective(case,ref)
    assert a==env.evaluation.reference_cost(case)
    return legal
def check(case,actions):
    # Even a faulty WASI worker cannot pass an action outside the trusted states.
    legal=host(case)
    if len(actions)!=len(legal):raise ValueError('wrong action count')
    out=[]
    for act,options in zip(actions,legal,strict=True):
        if type(act)!=int or act not in options:raise ValueError('illegal action')
        if len(set(options.values()))>=2:out.append(options[act])
    return out
run=st._bind(env.execute,HARNESS=HARNESS,evaluation=SimpleNamespace(replay_cost=check))
def replay(cases,src):
    assert len(cases)<=8
    if not src.strip():return [None]*len(cases)
    got=run(src,cases)
    assert len(got)==len(cases)
    return [v.get('cost')for v in got]
@lru_cache(None)
def count(stage,f):
    return [sum(len(set(mapping.values()))>=2 for mapping in host(case))for case in paths(stage)if case['family']==f]
@lru_cache(None)
def actions(stage,f,src):
    cases=[case for case in paths(stage)if case['family']==f]
    assert len(cases)==40
    key=env.digest([HARNESS,stage,f,cases,src,c.sha(HERE/'behavior.py')])
    folder=root/'cache';p=folder/(key+'.json')
    if p.exists():data=read(p)
    else:
        rows=[]
        for start in range(0,len(cases),8):
            t.guard()
            rows.extend(replay(cases[start:start+8],src))
            time.sleep(.08)
        data=dict(key=key,rows=rows)
        write(p,data)
    assert data['key']==key
    valid=[]
    for values,n in zip(data['rows'],count(stage,f),strict=True):
        if values is None:valid.extend([-1]*n)
        else:
            assert n==len(values)and all(v>=0 for v in values)
            valid.extend(values)
    return valid
within=[(i,j) for i,j in itertools.combinations(range(9),2) if i//3==j//3]
between=[(i,j) for i,j in itertools.combinations(range(9),2) if i//3!=j//3 and i%3!=j%3]
assert len(within)==9 and len(between)==18
def contrast(matrix):
    x=np.array(matrix)
    assert x.shape[0]==9 and x.ndim==2 and x.shape[1]>0
    complete=(x>=0).all(axis=0)
    def stats(pairs):
        ii,jj=zip(*pairs)
        a=x[list(ii)]
        b=x[list(jj)]
        known=(a>=0)&(b>=0)
        diff=known&(a!=b)
        return float(diff[:,complete].mean())if complete.any()else None,float(diff.mean()),float((diff|~known).mean())
    w,lw,uw=stats(within)
    b,lb,ub=stats(between)
    lo,hi=lb-uw,ub-lw
    d=b-w if b is not None else None
    assert -1<=lo<=hi<=1
    if complete.all():assert abs(d-lo)<1e-10 and hi==lo
    return dict(eligible=len(complete),complete=int(complete.sum()),usable=float(complete.mean()),within=w,between=b,excess=d,lower=lo,upper=hi)
def gather(stage,s):
    if stage=='abc':
        frozen,refs,_=readout.retrieve(s,36)
        chosen=['start','set','opt','same']
        load=lambda tag:read(c.cached(s,tag))
    else:
        frozen=read(t.home(s)/'frozen.json')
        assert frozen['panel']==env.digest(paths(stage))
        refs,_=t.draw_keys(s,frozen['docs'])
        assert read(t.home(s)/'end.json')==dict(frozen=env.digest(frozen),refs=refs)
        chosen=t.plan(s)+['same']
        load=lambda tag:read(t.record(s,tag))
    rows=[]
    for name in chosen:
        docs=frozen['docs'][name]
        grid=refs[name]
        assert len({tag for line in grid for tag in line})==9
        items=[load(tag)for line in grid for tag in line]
        assert all(item['skill']==docs[i//3]for i,item in enumerate(items))
        for f in c.inner.F:
            mat=[actions(stage,f,r['sources'][f])for r in items]
            rows.append(dict(stage=stage,seed=s,method=name,problem=f,texts=len(set(docs)),
                             programs=len({v['sources'][f]for v in items}),**contrast(mat)))
        print('scored',stage,s,name,'cache',actions.cache_info().misses,flush=True)
    return rows
def summary(stage,rows):
    out=[]
    for (name,f)in dict.fromkeys((a['method'],a['problem'])for a in rows):
        sub=[v for v in rows if v['method']==name and v['problem']==f]
        valid=[v for v in sub if v['excess']is not None]
        get=lambda key:fmean(v[key]for v in valid)if valid else None
        mean=lambda key:fmean(v[key]for v in sub)
        assert len({v['seed']for v in sub})==len(sub)==6
        out.append(dict(stage=stage,method=name,problem=f,seeds=len(sub),usable_seeds=len(valid),eligible=sub[0]['eligible'],
                        complete_rate=mean('usable'),within=get('within'),between=get('between'),excess=get('excess'),
                        lower=mean('lower'),upper=mean('upper'),positive=sum(v['excess']>1e-10 for v in valid)))
    scoring.out('behavior_'+stage+'_seeds',rows)
    scoring.out('behavior_'+stage+'_summary',out)
def tests():
    lib=Path(env.evaluation.__file__).read_text()
    for f,ref in [('tsp','nearest_tsp'),('cvrp','nearest_cvrp'),('bp','best_fit')]:
        a=next(r for r in c.panel() if r['family']==f)
        got=replay([a],lib+'\n'+env.evaluation.ENTRY[f]+'='+ref)
        seq=[];env.evaluation.objective(a,env.evaluation.REFERENCES[f],record=seq)
        assert got==[check(a,seq)] and len(got[0])>=1
        assert replay([a],'def '+env.evaluation.ENTRY[f]+'(*args): return -3')==[None]
    assert contrast([[i//3]*5 for i in range(9)])['excess']==1
    assert contrast([[0,1]]*9)['excess']==0
    assert contrast([[-1,1]]*9)['lower']==-.5
    assert contrast([[-1]]*9)['excess']is None
    a=dict(family='bp',items=[55,55,35],capacity=100)
    assert check(a,[0,0,0])==check(a,[0,0,1])==[45]
    assert check(a,[0,0,2])==[100]
    print('Behavior probe passed identical-action, invalid-action, equivalent-bin, difference and failure-bound checks.')
def entry(stage):
    assert stage in ('check','abc','confirm')
    root.mkdir(exist_ok=True)
    (root/'cache').mkdir(exist_ok=True)
    c.inner.D=root
    t.guard()
    if stage=='check':return tests()
    lock(root/'protocol.json',dict(main=env.digest(t.verify()),source=c.sha(HERE/'behavior.py'),
           plan=c.sha(HERE/'behavior.md'),harness=env.digest(HARNESS)))
    rows=[]
    for s in (c.SEEDS if stage=='abc' else t.CONF):
        rows+=gather(stage,s)
    summary(stage,rows)
if __name__=='__main__':entry(sys.argv[1])

