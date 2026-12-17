"""Prefixes of long packing streams with unchanged saved programs. No provider calls."""
import itertools,sys,time,os,math,csv
from types import SimpleNamespace
from collections import Counter
from statistics import fmean
from functools import lru_cache
from pathlib import Path
import trial as t
import scoring,public_packing as public,blind
from trial import HERE,c,env,read,write,lock,st,metrics_abc as met
import numpy as np
directory=HERE/'packing-transfer'
sizes=(64,200,1000)

def panel():
    block={}
    raw=list(csv.DictReader((HERE/'tables/published_packing_cases.csv').open()))
    bf={(r['case'],int(r['n'])):int(r['best_fit'])for r in raw if r['group']!='ABC'and r['interface']=='one'}
    assert len(bf)==180
    for key,seed,case in public.streams():
        if key=='ABC':continue
        n=len(case['items'])
        assert n in sizes and case['capacity']==100
        block.setdefault(seed,{}).update({n:case})
    assert len(block)==60
    out=[]
    for seed,group in block.items():
        x=group[1000]
        refs={n:bf[seed,n]for n in sizes}
        for n in sizes:
            assert x['items'][:n]==group[n]['items']
            assert refs[n]>=math.ceil(sum(group[n]['items'])/100)
        out.append((seed,x,refs))
    return out
def host(case,actions):
    if type(actions)!=list or len(actions)!=len(case['items']):raise ValueError('incomplete actions')
    # Replay against the trusted project objective and also reconstruct each bin.
    n=len(actions);assert n in sizes
    complete=env.evaluation.replay_cost(case,actions)
    free=[];nonbest=0;across=0;opened=0;res={}
    for j,(item,a) in enumerate(zip(case['items'],actions),1):
        ids=[i for i,b in enumerate(free) if b>=item]
        fresh=a==len(ids)
        space=case['capacity']if fresh else free[ids[a]]
        if ids:
            across+=1
            nonbest+=space!=min(free[i]for i in ids)
            opened+=fresh
        if fresh:free.append(space-item)
        else:free[ids[a]]=space-item
        if j in sizes:
            assert min(free)>=0 and case['capacity']*len(free)==sum(free)+sum(case['items'][:j])
            if j!=n:
                ref=env.evaluation.replay_cost(dict(case,items=case['items'][:j]),actions[:j])
                assert len(free)==ref
            res[str(j)]=dict(used=len(free),other=nonbest,options=across,opened=opened)
    assert len(free)==complete
    return res
wasm=st._bind(env.execute,evaluation=SimpleNamespace(replay_cost=host))
def chunk(src,cases,events):
    assert 1<=len(cases)<=4
    if not src.strip():return [dict(error='empty')for v in cases]
    t.guard()
    p=wasm(src,cases)
    if len(cases)>1 and all(row.get('error','').startswith('Batch execution failed:')for row in p):
        events['split']+=1
        half=len(cases)//2
        return chunk(src,cases[:half],events)+chunk(src,cases[half:],events)
    return p
def complete(src,cases,events):
    scores=[{}for _ in cases]
    need=list(range(len(cases)))
    for n in reversed(sizes):
        if not need:break
        part=[dict(cases[i],items=cases[i]['items'][:n],size=n)for i in need]
        vals=chunk(src,part,events)
        later=[]
        for i,v in zip(need,vals,strict=True):
            if 'cost'in v:scores[i].update(v['cost'])
            else:
                events['failed']+=1
                later.append(i)
                scores[i][str(n)]={'used':-1,'other':0,'options':0,'opened':0}
        need=later
    for v in scores:assert set(v)==set(map(str,sizes))
    return scores
@lru_cache(None)
def run(src):
    key=env.digest([sig,src])
    dest=directory/'cache'/(key+'.json')
    if dest.is_file():r=read(dest)
    else:
        rows=[];events=Counter()
        for j in range(0,len(cases),4):
            vals=complete(src,cases[j:j+4],events)
            rows.extend(vals)
            time.sleep(.055)
        r=dict(id=key,rows=rows,events=dict(events))
        write(dest,r)
    assert r['id']==key and len(r['rows'])==60
    return r
def collect(s):
    h=t.home(s)
    frozen=read(h/'frozen.json')
    pol=read(h/'retrieval.json')
    assert pol==blind.learn(t,s,frozen)
    refs,_=t.draw_keys(s,frozen['docs'])
    assert read(h/'end.json')==dict(frozen=env.digest(frozen),refs=refs)
    result=[];programs=[];grid=[]
    for name in t.plan(s):
        policy=pol['weights'][name]
        w=np.asarray(policy['one_family'])[:,80:]
        assert np.allclose(w,np.asarray(policy['one_near'])[:,80:]) and np.allclose(w,w[:,0,None])
        assert abs(w[:,0].sum()-1)<1e-10
        x=np.full((3,3,3,60),np.nan)
        v=np.zeros((3,3,3,60),int)
        for i,d in enumerate(refs[name]):
            doc=frozen['docs'][name][i]
            for j,tag in enumerate(d):
                saved=read(t.record(s,tag));assert saved['tag']==tag and doc==saved['skill']
                src=saved['sources']['bp']
                packet=run(src)
                for num,n in enumerate(sizes):
                    for k,((code_id,cs,rv),vals) in enumerate(zip(raw,packet['rows'],strict=True)):
                        e=vals[str(n)];bf=rv[n];cost=e['used']
                        if cost>0 and not e['other']:assert bf==cost
                        price=100*(bf/cost-1)if cost>0 else -100.
                        x[i,j,num,k]=price
                        v[i,j,num,k]=int(e['other']>0)
                        programs.append(dict(seed=s,method=name,slot=i+1,draw=j+1,n=n,stream=code_id,reference=bf,
                            **e,score=price,source=env.digest(src)[:16]))
        assert np.isfinite(x).all()
        for j,n in enumerate(sizes):
            a=x[:,:,j]
            stats,more=met.per_family(a,np.zeros((3,3,12)))
            pref=dict(seed=s,method=name,n=n)
            result.append(dict(**pref,**{k:stats[k]for k in ('set','fixed','gain','held_set','held_gain')},
                 pre=float((a*w[:,0,None,None]).sum(0).mean()),fewer=float((a>0).mean()),equal=float((a==0).mean()),
                 more=float(((a<0)&(a>-100)).mean()),failure=float((a==-100).mean()),
                 changed=float(v[:,:,j].mean()),changed_but_tied=float((v[:,:,j]*(a==0)).mean()),
                 set_positive=float((more['best']>1e-9).mean()),set_zero=float((abs(more['best'])<1e-9).mean())))
            assert abs(sum(result[-1][k]for k in ('more','equal','fewer','failure'))-1)<1e-8
            for k,(stream,cs,rv)in enumerate(raw):
                grid.append(dict(**pref,stream=stream,reference=rv[n],set=float(more['best'][k]),
                    average=float(a[:,:,k].mean()),pre=float((a[:,:,k]*w[:,0,None]).sum(0).mean())))
        print('checked',s,name,'sources',run.cache_info().misses,flush=True)
    return result,programs,grid
def do_test():
    data=[v[1]for v in raw[:4]]
    src='def score(item,bins): return [-z for z in bins]'
    ev=Counter()
    ans=complete(src,data,ev)
    for j,(seed,x,rv) in enumerate(raw[:4]):
        for n in sizes:
            assert ans[j][str(n)]['used']==rv[n] and ans[j][str(n)]['other']==0
    a=complete('def score(item,bins): return 2',data[:1],ev)
    assert all(v['used']==-1 for v in a[0].values())
    src='count=0\ndef score(item,bins):\n global count\n count+=1\n if count>=298: raise ValueError()\n return [0]*len(bins)'
    y=complete(src,data[:1],ev)
    assert y[0]['1000']['used']==-1 and y[0]['200']['used']>0 and y[0]['64']['used']>0
    print('Verified all 60 nested streams, four Best Fit trajectories, invalid output and valid early prefixes.')
def summary():
    data=[];rawp=[];results=[]
    for s in t.CONF:
        r,p,g=collect(s)
        data+=r;rawp+=p;results+=g
    assert len(data)==6*4*3 and len(rawp)==6*4*3*9*60
    sigmas=[];pairs=[]
    for n in sizes:
        ref=[z for z in data if z['n']==n and z['method']=='informed']
        for m in t.plan(t.CONF[0]):
            vals=[z for z in data if z['method']==m and z['n']==n]
            assert len(vals)==6 and [z['seed']for z in vals]==list(t.CONF)
            sigmas.append(dict(n=n,method=m,seeds=len(vals),
                **{k:fmean(i[k]for i in vals)for k in list(vals[0])[3:]}))
            if m!='informed':
                for k in ('set','fixed','gain','pre','held_gain'):
                    pairs.append(dict(n=n,first=m,second='informed',metric=k,
                        **met.paired([x[k]-y[k]for x,y in zip(vals,ref,strict=True)])))
    scoring.out('packing_transfer_seeds',data)
    scoring.out('packing_transfer_summary',sigmas)
    scoring.out('packing_transfer_pairs',pairs)
    scoring.out('packing_transfer_cases',results)
    # Compress plain per-program outcomes in place rather than keeping a large CSV.
    import gzip,io
    q=io.StringIO()
    f=csv.DictWriter(q,fieldnames=list(rawp[0]));f.writeheader();f.writerows(rawp)
    dest=HERE/'tables'/'packing_transfer_programs.csv.gz'
    dest.write_bytes(gzip.compress(q.getvalue().encode(),compresslevel=4,mtime=0))
    assert sum(1 for _ in csv.DictReader(gzip.open(dest,'rt')))==len(rawp)
    print('Verified',len(data),'paired cells and',len(rawp),'program outcomes')
if __name__=='__main__':
    directory.mkdir(exist_ok=True)
    (directory/'cache').mkdir(exist_ok=True)
    t.c.inner.D=directory
    t.guard()
    raw=panel()
    cases=[x[1]for x in raw]
    sig=dict(protocol=c.sha(HERE/'packing-transfer.md'),source=c.sha(HERE/'packtransfer.py'),
             cohort=env.digest(raw),main=env.digest(t.verify()),runner=env.digest(env.HARNESS))
    if sys.argv[1]=='check':do_test()
    elif sys.argv[1]=='seal':lock(directory/'manifest.json',sig)
    else:
        assert sys.argv[1]=='confirm'and sig==read(directory/'manifest.json')
        summary()

