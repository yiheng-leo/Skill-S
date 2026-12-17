"""Independent cost, task visibility, data separation and selection checks."""
import sys,json,hashlib
from statistics import fmean
import numpy as np
import trial as t,scoring
from trial import c,env,read,home,DEV,CONF,HERE,proposal,record
from functools import lru_cache
from collections import defaultdict,Counter
def matrix(v):
    """v [skill, 36 selection instances]. This is a description of active skills."""
    assert v.shape==(3,36)
    data={}
    for n,f in enumerate(c.inner.F):
        a=v[:,n::3]
        data[f]=float(a.max(0).mean())
    data['set']=float(v.max(0).mean())
    data['fixed']=float(v.reshape(3,12,3).mean(1).max(0).mean())
    data['gain']=data['set']-data['fixed']
    assert np.isclose(fmean(data[f] for f in c.inner.F),data['set'])
    return data

def archive(s,m):
    h=home(s)
    if m in ('opt','informed'):
        hist=[read((c.optpath(s,36,i) if m=='opt' and s in DEV else h/m/str(i))/'history.json')for i in range(3)]
        for v in hist:
            assert len(v)==12 and v[0]['skill']==c.S0
            for r in v:
                rr=read(record(s,r['tag']))
                assert rr['selection']==r['selection']and r['skill']==rr['skill']
        for idx in range(1,13):
            docs=[r[idx-1]for r in hist]
            cols=np.array([r['selection'] for r in docs])
            each=[read(record(s,v['proposed_tag']))['skill']for g in hist for v in g[:idx] if v['proposed_tag']]
            yield (idx*3,[r['skill'] for r in docs],each,cols)
    else:
        doc=t.state(s,m)
        hist=doc['members'][:18]
        assert len(hist)==18 and len(doc['rounds'])>=6 and hist[0]['skill']==c.S0
        for v in hist:
            assert len(v['cache_tags'])==2
            for k,w in zip(v['cache_tags'],v['observations'],strict=True):
                imp=read(record(s,k))
                assert imp['skill']==v['skill'] and imp['design']+imp['selection']==w
        for i,r in enumerate(doc['rounds'][:6]):
            b=6*(i+1)
            z={mem['id']:mem for mem in hist[:b//2]}
            chosen=[z[k]for k in r['ids']]
            each=[m['skill']for m in z.values()]
            cols=np.array([m['observations'] for m in chosen])[:,:,84:].mean(1)
            yield (b,[m['skill']for m in chosen],each,cols)

def path(s,m):
    rows=[]
    for b,doc,each,col in archive(s,m):
        rows.append(dict(seed=s,method=m,budget=b,archive=len(set(each)),live=len(set(doc)),**matrix(col)))
    assert b==36
    if (home(s)/'frozen.json').exists():
        out=read(home(s)/'frozen.json')['docs'][m]
    else:out=read(c.base(s)/'exports'/f'{m}-36.json')
    assert doc==out
    return rows
def verify_job(s,base,code,receipt):
    path=base/code
    obj=read(path)
    params=obj['request']
    assert obj['arm']==receipt['arm']
    assert hashlib.sha256(json.dumps(params,sort_keys=True,ensure_ascii=False).encode()).hexdigest()==obj['signature']
    assert params['model']==env.MODEL
    usage=obj['completion']['usage']
    assert usage['prompt_tokens']==receipt['input_tokens'] and usage['completion_tokens']==receipt['output_tokens']
    assert usage['prompt_tokens']+usage['completion_tokens']==usage['total_tokens']
    z=code.split('/')
    assert z[3]==str(s)
    full='\n'.join(r['content']for r in params['messages'])
    rule=t.interface(s in CONF)
    if z[1]=='impl':
        assert len(z)==9 and z[6]=='inner'
        role=z[2];tag='/'.join(z[1:6]);j=int(z[4]);f=z[7];n=int(z[8].split('.')[0])
        v=read(record(s,tag))
        assert v['tag']==tag and env.digest(v['skill'])[:24]==z[5]
        assert params['seed']==c.x.evalseed(s,role,j,f,n)
        req=params['messages'][-1]['content']
        assert req.startswith(rule[f]) and env.evaluation.CONTRACT in req and v['skill'] in req
        assert n in (1,2)
        if n==2:assert v['trials'][f][0]['source']in req
        return 'impl',True,False
    assert z[1]=='ops'
    return z[2],all(v in full for v in rule.values())and env.evaluation.CONTRACT in full,proposal.PRIOR in full

def audit(s):
    h=home(s);logs=scoring.receipts(s)
    # A path unaccounted for here is a real failure. Historic calls are paid only once.
    current=[v for (root,key),v in logs.items()if root==h]
    lines=list((h/'usage.jsonl').open())
    assert len(current)==len(lines)
    raw={str(p.relative_to(h))for p in (h/'requests').rglob('*.json')}
    assert {r['path']for r in current}==raw
    used=set()
    by=[]
    for m,grid in read(h/'end.json')['refs'].items():
        keys=[k for g in grid for k in g]
        account,seen=scoring.costs(s,m,keys)
        used|=seen
        signal=Counter()
        for origin,name in seen:
            role,complete,prior=verify_job(s,origin,name,logs[origin,name])
            flavor='coding'if role=='impl'else'writing'
            signal[flavor]+=1
            signal['full_'+flavor]+=int(complete)
            signal['prior_'+flavor]+=int(prior)
        assert signal['coding']==6*(account['train_draws']+9)
        assert signal['full_coding']==signal['coding']
        if m not in ('opt',):assert signal['full_writing']==signal['writing'],(m,signal)
        if m in ('prior','transfer')or(m in ('match','top','same','postopt','informed')and t.plan(s)[-1]in ('prior','transfer')):
            assert signal['prior_writing']==signal['writing']
        by.append(dict(seed=s,method=m,**{k:signal[k]for k in ('coding','full_coding','writing','full_writing','prior_writing')},
                       calls=account['train_calls']+account['test_calls'],tokens=account['tokens']))
    assert raw=={key for origin,key in used if origin==h}
    totals=dict(seed=s,calls=len(current),tokens=sum(v['input_tokens']+v['output_tokens']for v in current))
    for phase in ('train','readout'):
        rows=[v for v in current if v['arm'].endswith('/'+phase)]
        totals[phase+'_calls']=len(rows)
        totals[phase+'_tokens']=sum(v['input_tokens']+v['output_tokens']for v in rows)
        assert totals[phase+'_tokens']<=c.cityu.LIMITS[phase]
    assert totals['train_calls']+totals['readout_calls']==totals['calls']
    # On this data storage layer the readout files must have been created after export.
    frozen_time=(h/'frozen.json').stat().st_mtime_ns
    blind_time=(h/'retrieval.json').stat().st_mtime_ns
    earliest=min((h/v['path']).stat().st_mtime_ns for v in current if v['arm'].endswith('/readout'))
    assert frozen_time<=blind_time<=earliest,(frozen_time,blind_time,earliest)
    totals['policy_before_readout']=1
    return totals,by

def verify(stage):
    t.verify()
    if stage=='check':
        p=[q for s in DEV for m in ('set','opt') for q in path(s,m)]
        assert len(p)==54
        receipts=scoring.receipts(DEV[0])
        for key,v in list(receipts.items())[:35]:verify_job(DEV[0],*key,v)
        print('Archived selection checks passed',len(p))
        return
    assert stage in ('dev','confirm')
    ids=DEV if stage=='dev'else CONF
    done=[s for s in ids if (home(s)/'end.json').exists()]
    if '--final'in sys.argv:assert len(done)==len(ids)
    totals=[];prompts=[];curves=[]
    for s in done:
        x,y=audit(s);totals.append(x);prompts+=y
        for m in t.plan(s)[1:]:curves.extend(path(s,m))
        print('audit',s,x)
    for k,v in (('physical',totals),('coverage',prompts),('trajectory',curves)):
        scoring.out(stage+'_'+k,v)
if __name__=='__main__':verify(sys.argv[1])
