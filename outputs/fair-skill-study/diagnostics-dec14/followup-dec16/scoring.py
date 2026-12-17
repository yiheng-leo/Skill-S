"""Paired scores and budget audit for the follow-up. No client is created."""
import blind
import trial as t
from trial import (HERE,DEV,CONF,home,read,env,record,c,metrics_abc as met,VAR)
from collections import Counter,defaultdict
from functools import lru_cache
from statistics import fmean
import numpy as np
import csv,sys,json,os
METRICS=('set','fixed','gain','held_set','held_fixed','held_gain','blind','mean_slot','strict','failed_programs','no_clean_option')
def out(name,rows):
    if not rows:return
    path=HERE/'tables'/f'{name}.csv';path.parent.mkdir(exist_ok=True)
    tmp=path.with_suffix('.csv.new')
    with tmp.open('w',encoding='utf-8',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(({k:round(v,10)if isinstance(v,float)else v for k,v in r.items()}for r in rows))
    tmp.replace(path)

@lru_cache(None)
def receipts(s):
    results={}
    roots=[home(s)]
    if s in DEV:roots.extend([c.OLD,c.base(s)])
    for p in roots:
        path=p/'usage.jsonl'
        if not path.exists(): continue
        with path.open() as f:
            for item in f:
                if not item.endswith('\n'):continue
                if f'/{s}/' not in item:continue
                r=json.loads(item)
                key=r['path']
                if not key.startswith(('requests/ops/','requests/impl/')):continue
                if key.split('/')[3]!=str(s):continue
                assert (p,key)not in results
                results[(p,key)]=r
    return results
def implkeys(s,tags):
    for tag in tags:
        root=record(s,tag).parents[4]
        assert root in (home(s),c.OLD,c.base(s)if s in DEV else home(s))
        for f in met.F:
            for n in (1,2):yield (root,f'requests/{tag}/inner/{f}/{n}.json')
def costs(s,name,tags):
    keys=receipts(s)
    method=t.plan(s)[-1] if name in ('same','match','top') else name
    if method=='postopt':method='informed'
    work=home(s)
    ops=[]
    if method=='start':used=set()
    elif method in ('informed','opt'):
        pfx= 'd14-simple-opt-3-36' if method=='opt' else method
        hist=[read((c.optpath(s,36,j)if s in DEV and method=='opt'else work/method/str(j))/'history.json') for j in range(3)]
        assert all(len(r)==12 and r[0]['skill']==c.S0 for r in hist)
        used={v['proposed_tag']for h in hist for v in h if v['proposed_tag']}
        ops=[key for key in keys if key[1].startswith(f'requests/ops/{pfx}/{s}/')]
        assert 3<=len(used)<=36 and ops
    else:
        members=t.state(s,method)['members'][:18]
        assert len(members)==18 and members[0]['skill']==c.S0
        used={tag for v in members for tag in v['cache_tags']}
        pfx='d14-simple-set-3' if method=='set'else method
        expect={f'requests/ops/{pfx}/{s}/0/'+v['proposal_tag']+'.json'for v in members[1:]}
        ops=[key for key in keys if key[1]in expect]
        assert len(ops)==17 and len(used)==36,(method,len(ops),len(used))
    train=ops+list(implkeys(s,sorted(used)))
    test=list(implkeys(s,tags))
    assert len(set(test))==len(test)==54
    z=dict(opportunities=36 if method!='start' else 0,train_draws=len(used),test_draws=9,
           train_texts=len({read(record(s,k))['skill']for k in used}),operator_calls=len(ops))
    for phase,jobs in [('train',train),('test',test)]:
        assert len(jobs)==len(set(jobs))
        for key in jobs:assert key in keys,key
        z[phase+'_calls']=len(jobs)
        for io in ['input','output']:
            z[phase+'_'+io]=sum(keys[q][io+'_tokens'] for q in jobs)
        z[phase+'_tokens']=z[phase+'_input']+z[phase+'_output']
    z['tokens']=z['train_tokens']+z['test_tokens']
    return z,set(train+test)

def arrays(s):
    root=home(s)
    frozen=t.freeze(s)
    end=read(root/'end.json')
    refs,jobs=t.draw_keys(s,frozen['docs'])
    assert end==dict(frozen=env.digest(frozen),refs=refs)
    data={};des={}
    for tag,(j,doc)in jobs.items():
        r=read(record(s,tag))
        assert r['tag']==tag and r['skill']==doc
        obs=read(root/'scored'/(tag.replace('/','_')+'.json'))
        assert obs['implementation']==env.digest(r) and obs['tag']==tag
        assert obs['selection']==r['selection'] and obs['panel']==frozen['panel']
        assert len(obs['scores'])==120 and np.isfinite(obs['scores']).all()
        data[tag]=obs
        des[tag]=r['design']
    charged=set()
    for method,grid in refs.items():
        x,w=[np.array([[data[k][d] for k in g]for g in grid])for d in ('scores','selection')]
        design=met.grouped([[des[k]for k in g]for g in grid])
        cost,seen=costs(s,method,[k for g in grid for k in g])
        charged.update(seen)
        yield method,x,w,design,cost
    physical={key for key in receipts(s)if key[0]==root}
    # Later separately allocated arms can spend additional calls in this namespace only
    # when explicitly named. The supplementary control has a separate ledger.
    assert physical<=charged,(s,len(physical-charged))
def results(s):
    seedrows=[];family=[];maps=[]
    policy=read(home(s)/'retrieval.json')
    assert policy==blind.learn(t,s,t.freeze(s))
    for name,x,w,d,cost in arrays(s):
        pre=dict(seed=s,method=name)
        actual,r=met.evaluate(x,w)
        masked=(d==-100).any(-1)|(d.mean(-1)<0)
        safe=np.where(masked[:,:,:,None],0,x.reshape(3,3,3,40))
        valid=np.where(masked[:,:,None,:],0,w.reshape(3,3,12,3))
        fallback,_=met.evaluate(safe.reshape(3,3,120),valid.reshape(3,3,36))
        dup=len(set(read(home(s)/'frozen.json')['docs'][name]))
        row={**pre,**actual,**cost,'distinct':dup,'replaced':int(masked.sum())}
        row.update(blind.evaluate(policy['weights'][name],x))
        row.update({'guard_'+k:fallback[k]for k in METRICS})
        for j,f in enumerate(met.F):
            fam,per=r[j]
            family.append(dict(**pre,problem=f,**fam))
            row.update({f+'_'+k:fam[k]for k in ('set','fixed','gain','held_gain')})
            for i in range(40):
                maps.append(dict(**pre,problem=f,case=i+1,**{'slot'+str(z+1):float(per['value'][z,i])for z in range(3)},
                             best=float(per['best'][i]),held=float(per['held'][i]),strict=int(per['strict'][:,i].sum())))
        seedrows.append(row)
    return seedrows,family,maps

def subsets(rows,keys):
    bins=defaultdict(list)
    for r in rows:bins[tuple(r[k]for k in keys)].append(r)
    for key,part in bins.items():
        keep={k:v for k,v in zip(keys,key)}
        yield dict(**keep,n=len(part),**{k:fmean(float(x[k])for x in part)for k in part[0]if k not in (*keys,'seed')})
def decision(summary):
    by={r['method']:r for r in summary}
    cutoff=max(by[name]['set']for name in ('start','set'))
    qualifies=[name for name in VAR if by[name]['set']>cutoff and by[name]['held_gain']>0]
    def key(n):
        v=by[n]
        return (-min(v['set'],v['held_set']),-v['set'],v['train_tokens'],n)
    return dict(method=min(qualifies or VAR,key=key),screen=qualifies,threshold=cutoff)
def compare(rows,stage):
    get={ (d['seed'],d['method']):d for d in rows}
    ids=sorted({d['seed']for d in rows})
    pairs=[]
    if stage=='dev':
        contrasts=[(i,j) for i in VAR for j in ('set','opt','start')]+[('prior','rewrite'),('transfer','prior')]
    else:
        win=read(HERE/'choice.json')['method']
        contrasts=[(win,j)for j in ('informed','postopt','set','start','same','match','top')]+[('match','top'),('set','informed'),('postopt','informed')]
    for a,b in contrasts:
        for metric in (*METRICS,'one_near','one_family','all_near','all_family','guard_set','guard_gain','guard_held_gain','train_tokens','tokens','tsp_set','cvrp_set','bp_set'):
            x=[get[s,a][metric]-get[s,b][metric]for s in ids]
            pairs.append(dict(first=a,second=b,metric=metric,**met.paired(x)))
    return pairs
def analyze(stage,freeze=False):
    assert stage in ('dev','confirm')
    ids=DEV if stage=='dev' else CONF
    done=[s for s in ids if (home(s)/'end.json').exists()]
    if not done:print('pending',stage);return
    seed=[];family=[];maps=[]
    for s in done:
        a,b,d=results(s)
        seed+=a;family+=b;maps+=d
    summary=list(subsets(seed,('method',)))
    for n,values in [('seeds',seed),('families',family),('cases',maps),('summary',summary),('pairs',compare(seed,stage))]:
        out(stage+'_'+n,values)
    print(stage,'complete',done)
    for row in summary:
        print(row['method'],' '.join(f"{k} {row[k]:.3f}" for k in ('set','fixed','gain','held_set','held_gain','guard_set','failed_programs')))
    if stage=='dev'and len(done)==len(ids):
        v=decision(summary)
        v.update(manifest=env.digest(read(HERE/'manifest.json')),input_hash=env.digest(seed))
        print('decision',v)
        if freeze: c.lock(HERE/'choice.json',v)
    return summary
if __name__=='__main__':
    t.verify()
    analyze(sys.argv[1], '--choose' in sys.argv)

