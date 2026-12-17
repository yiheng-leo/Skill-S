"""Audit unmodified readout versus interface clarification and held-out scheduling.
Read-only with respect to all raw data. No gateway is opened.
"""
import numpy as np, sys, json, statistics
from collections import Counter
import probe as p
from probe import main as t,c,env,read,root,scoring,met,readout
from pathlib import Path
from functools import lru_cache

def ledger(folder):
    out={}
    with (folder/'usage.jsonl').open()as inp:
        for line in inp:
            v=json.loads(line)
            assert v['path'] not in out
            out[v['path']]=v
    return out

def fetch(task,s):
    sig,refs,items=p.prepare(task,s)
    folder=root(task,s)
    assert read(folder/'design.json')==sig
    assert read(folder/'done.json')==dict(seed=s,refs=refs,sig=env.digest(sig))
    calls=ledger(folder)
    charged=set()
    data={}
    for tag,(j,doc) in items.items():
        r=read(folder/(tag+'.json'))
        assert tag==r['tag'] and doc==r['skill']
        keys=[]
        for f in (met.F if task=='rules' else ('flow',)):
            tt=r['trials'][f] if task=='rules'else r['trials']
            assert len(tt)==2
            choice=max(tt,key=c.inner.key)
            assert all(len(v['design'])==28 for v in tt)
            assert (r['selected'][f]if task=='rules'else r['selected'])==choice['iteration']
            assert r['sources'][f]==(choice['source'] if max(choice['design'])>-100 else '')
            for n in (1,2):
                key='requests/'+tag+'/inner/'+f+'/'+str(n)+'.json'
                new=read(folder/key)['request']
                assert new['seed']==c.x.evalseed(s, 'abc_readout'if task=='rules' else task,j,f,n) and new['model']==env.MODEL
                assert key in calls
                assert env.strip_fence((read(folder/key)['completion']['choices'][0]['message'].get('content')or'').strip())==tt[n-1]['source']
                if task=='rules':
                    old=read(c.base(s)/key)['request']
                    assert {k:x for k,x in old.items()if k!='messages'}=={k:x for k,x in new.items()if k!='messages'}
                    assert new['messages'][:-1]==old['messages'][:-1]
                    u=new['messages'][-1]['content']
                    v=old['messages'][-1]['content']
                    assert u.startswith(t.interface(True)[f])and v.startswith(t.interface(False)[f])
                    assert u.split('\nPrior program:\n')[0].replace(t.interface(True)[f],t.interface(False)[f],1)==v.split('\nPrior program:\n')[0]
                charged.add(key);keys.append(key)
        z=read(folder/'cases'/(env.digest(tag)+'.json'))
        assert z['tag']==tag and z['stamp']==env.digest(r) and z['selection']==r['selection']
        assert len(z['scores'])==(120 if task=='rules'else 30)
        assert len(z['errors'])==z['scores'].count(-100)
        data[tag]={**z,'receipts':keys}
    assert set(calls)==charged
    return refs,data,calls

def tokens(keys,ledger):
    return dict(calls=len(keys),**{f:sum(ledger[k][f]for k in keys)for f in ('input_tokens','output_tokens')},
                total_tokens=sum(ledger[k]['input_tokens']+ledger[k]['output_tokens']for k in keys))

def measure(task,refs,data):
    for method,grid in refs.items():
        arrays=[np.array([[data[k][d] for k in g]for g in grid])for d in ('scores','selection')]
        if task=='rules':
            r,f=met.evaluate(*arrays)
            groups={name:row[0]for name,row in zip(met.F,f)}
        else:
            r=met.per_family(*arrays)[0]
            groups={f'20x{m}':met.per_family(arrays[0][:,:,i*10:(i+1)*10],arrays[1])[0] for i,m in enumerate([5,10,20])}
        yield method,r,groups

def evaluate(task,final=False):
    assert task in ('rules','flow')
    ids=c.SEEDS if task=='rules'else t.CONF
    summaries=[];families=[];resources=[];spend=[];unique=[]
    done=[s for s in ids if (root(task,s)/'done.json').exists()]
    if final:assert len(done)==len(ids)
    if not done:
        print('pending',task)
        return
    for s in done:
        refs,data,calls=fetch(task,s)
        label='clarified'if task=='rules' else 'flowshop'
        spend.append(dict(seed=s,**tokens(calls,calls)))
        for m,grid in refs.items():
            keys=[k for g in grid for tag in g for k in data[tag]['receipts']]
            assert len(keys)==len(set(keys))==(54 if task=='rules'else 18)
            resources.append(dict(seed=s,method=m,**tokens(keys,calls)))
        if task=='rules':
            plan,prior,ctrl=readout.retrieve(s,36)
            assert all(v==prior[k]for k,v in refs.items())
            items=[('original',ctrl),(label,data)]
        else:items=[(label,data)]
        for table,raw in items:
            for m,r,groups in measure(task,refs,raw):
                start=dict(seed=s,condition=table,method=m)
                summaries.append({**start,**r})
                families.extend(dict(**start,group=group,**x)for group,x in groups.items())
        for tag,row in data.items():
            mask=np.array(row['scores'])==-100
            if task=='rules':
                for pos,f in enumerate(met.F):
                    x=np.array(ctrl[tag]['scores'])[pos*40:(pos+1)*40]
                    y=np.array(row['scores'])[pos*40:(pos+1)*40]
                    unique.append(dict(seed=s,key=tag,problem=f,old_invalid=int((x==-100).any()),new_invalid=int((y==-100).any()),
                                       old_mean=float(np.mean(x)),new_mean=float(np.mean(y)),unchanged_score_vector=int(np.allclose(x,y))))
    by={(r['seed'],r['method'],r['condition']):r for r in summaries}
    if task=='rules':
        contrasts=[('clarified',m,'original',m) for m in ('start','set','opt')]
    else:
        updated=read(t.HERE/'choice.json')['method']
        contrasts=[('flowshop',updated,'flowshop',m)for m in ('start','set','informed')]
    pairs=[]
    for f,v,h,b in contrasts:
        for metric in met.KEYS:
            series=[by[s,v,f][metric]-by[s,b,h][metric]for s in done]
            pairs.append(dict(first=f+'-'+v,second=h+'-'+b,metric=metric,**met.paired(series)))
    view=list(scoring.subsets(summaries,('condition','method')))
    for k,rows in (('summary',view),('seeds',summaries),('families',families),('pairs',pairs),('resources',resources),('physical',spend),
                   ('family_summary',list(scoring.subsets(families,('condition','method','group')))),('unique',unique)):
        scoring.out(task+'_'+k,rows)
    print(task,'done',done)
    for r in view:
        print(r['condition'],r['method'],' '.join(f"{k} {r[k]:.3f}"for k in ('set','fixed','gain','held_set','held_gain','failed_programs')))
    if unique:
        print('Unique matched programs, original failure x updated failure',dict(Counter((x['old_invalid'],x['new_invalid'])for x in unique)))
    print('paid',sum(r['calls']for r in spend),'tokens',sum(r['total_tokens']for r in spend))

def checks():
    for s in c.SEEDS:
        _,old,rows=readout.retrieve(s,36)
        refs={m:old[m]for m in ('start','set','opt')}
        g=list(measure('rules',refs,rows))
        assert len(g)==3
        for k,r,st in g:
            assert abs(r['set']-r['fixed']-r['gain'])<1e-7
        mock={tag:dict(scores=rec['scores'][:30],selection=rec['selection'][:12])for tag,rec in rows.items()}
        g=list(measure('flow',refs,mock))
        assert len(g)==3
    print('Verified metrics against six archived readouts and confirmed array shapes.')

if __name__=='__main__':
    if sys.argv[1]=='check':checks()
    else:evaluate(sys.argv[1],'--final'in sys.argv)

