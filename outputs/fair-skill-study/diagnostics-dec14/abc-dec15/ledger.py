"""Read provider receipts. Charge each method its stand-alone cost, and also report physical requests once.
No client and no model calls. Validate per-prefix totals against the older ledger before use.
"""
from collections import defaultdict,Counter
from pathlib import Path
from functools import lru_cache
import json,csv
import core as c
import candidates as gen,selection
from core import read,base,HERE,OLD,env
OPTS=('opt','set','wide','random')
def lines(p):
    if p.is_file():
        with p.open() as f:
            for line in f:
                if line.endswith('\n'):
                    yield json.loads(line)
def norm(h):
    return str(h.relative_to(OLD))
def stats(rows):
    result=Counter()
    for row in rows:
        for stem in ('',row['kind']+'_'):
            result[stem+'calls']+=1
            a,b=[row[k]for k in ('input_tokens','output_tokens')]
            result[stem+'input_tokens']+=a
            result[stem+'output_tokens']+=b
            result[stem+'tokens']+=a+b
    return result
def attach(prefix,ctr):
    return {prefix+k:ctr[k]for k in ('calls','input_tokens','output_tokens','tokens',
        'heuristic_calls','heuristic_tokens','operator_calls','operator_tokens')}
class Book:
    def __init__(self):
        self.ledger={}
        self.opt_by_stage=defaultdict(list)
        for home in (OLD,*(base(s)for s in c.SEEDS)):
            for r in lines(home/'usage.jsonl'):
                path=r['path']
                if home==OLD and not path.startswith(('requests/impl/train/', 'requests/ops/d14-simple-set-3/', 'requests/ops/d14-simple-opt-3-')):continue
                key=(norm(home),path)
                assert key not in self.ledger, ('duplicate receipt',key)
                assert all(type(r[k])is int and r[k]>=0 for k in ('input_tokens','output_tokens'))
                self.ledger[key]=r
                if path.startswith('requests/ops/d14-simple-opt-3-'):
                    parts=path.split('/')
                    assert parts[-3]=='optimizer'
                    idx=(int(parts[3]),int(parts[2].split('-')[-1]),int(parts[4]),parts[-2])
                    self.opt_by_stage[idx].append(key)

    @lru_cache(None)
    def impl(self,s,tag):
        p=c.cached(s,tag)
        root=OLD if p.is_relative_to(OLD/'impl')else base(s)
        row=read(p)
        assert tag==row['tag'] and tag.endswith(env.digest(row['skill'])[:24])
        keys=tuple((norm(root),f'requests/{tag}/inner/{f}/{n}.json')for f in c.inner.F for n in (1,2))
        assert all(self.ledger[k]['kind']=='heuristic'for k in keys)
        return keys
    def charge(self,keys):
        return stats(self.ledger[k]for k in keys)
    @lru_cache(None)
    def stream(self,s,k,cap):
        """List of logical milestones (6 training opportunities). Use the schedule's own horizon."""
        assert k in OPTS and cap in c.BUDGETS
        used=[]; seen=set();increment=[]
        steps=[]
        if k=='opt':
            hist=selection.opt_history(s,cap)
        else:
            data=gen.data(s,k)
            assert len(data['members'])>=cap//2
        totals=Counter()
        unique=set()
        for i in range(cap//6):
            increments=[];trials=[]
            new_texts=[]
            if k=='opt':
                for j,chain in enumerate(hist):
                    for row in chain[2*i:2*i+2]:
                        o=self.opt_by_stage[s,cap,j,row['stage']]
                        if row['stage']=='initial':assert not o
                        increments.extend(o)
                        tag=row['proposed_tag']
                        if tag:
                            trials.append(tag)
                            if tag in seen:
                                assert row['reused']
                            else:
                                seen.add(tag); increments.extend(self.impl(s,tag))
                                new_texts.append(tag.split('/')[-1])
                retained=[[chain[2*i+1]['tag']]for chain in hist]
            else:
                for m in data['members'][3*i:3*i+3]:
                    if m['slot']:
                        loc,key=m.get('request',('.',gen.ordinary(s).key+'/'+m['proposal_tag']))
                        op=(loc,'requests/'+key+'.json')
                        assert self.ledger[op]['kind']=='operator'
                        increments.append(op)
                    new_texts.append(env.digest(m['skill'])[:24])
                    for tag in m['cache_tags']:
                        assert tag not in seen
                        seen.add(tag);increments.extend(self.impl(s,tag))
                        trials.append(tag)
                retained=[m['cache_tags'] for m in selection.upto(data,3*(i+1))]
            unique.update(new_texts)
            used+=increments
            totals+=self.charge(increments)
            assert totals['heuristic_calls']==6*len(seen)
            steps.append(dict(seed=s,method=k,horizon=cap,budget=6*(i+1),draws=len(seen),n_texts=len(unique),
                              retained=retained,attempts=trials,receipts=increments,
                              **attach('train_',totals)))
        assert len(used)==len(set(used))
        if k=='opt':
            assert len(seen)==selection.used(s,cap)
            expected={it for key,g in self.opt_by_stage.items() if key[:2]==(s,cap) for it in g}
            assert set(used)>=expected
        else:
            assert len(seen)==cap and totals['operator_calls']==cap//2-1
        return steps
    def training(self,s,k,cap,actual=None):
        if k=='start':return set(),set()
        basearm=k if k in OPTS else 'set'
        n=actual if k=='actual' else cap
        assert 6<=n<=cap
        if n%6==0:
            steps=self.stream(s,basearm,cap)[:n//6]
            tags={a for row in steps for a in row['attempts']}
            return {a for row in steps for a in row['receipts']},tags
        assert k=='actual'and n%2==0
        data=gen.data(s,'set')
        used=set();tags=set()
        for m in data['members'][:n//2]:
            if m['slot']:
                loc,key=m.get('request',('.',gen.ordinary(s).key+'/'+m['proposal_tag']))
                used.add((loc,'requests/'+key+'.json'))
            for tag in m['cache_tags']:
                tags.add(tag)
                used.update(self.impl(s,tag))
        assert len(tags)==n and len(used)==n*6+n//2-1
        return used,tags
    def cost(self,plan,refs,k):
        s,cap=plan['seed'],plan['opportunities']
        train,tags=self.training(s,k,cap,plan['actual_b'])
        test={q for tt in refs[k]for t in tt for q in self.impl(s,t)}
        assert len(test)==54 and not(train&test)
        t,r=self.charge(train),self.charge(test)
        assert t['heuristic_calls']==len(tags)*6 and r['heuristic_calls']==54
        allowed=0 if k=='start' else plan['actual_b']if k=='actual'else cap
        out=dict(allocated=allowed,train_draws=len(tags),unused=allowed-len(tags),
                 train_texts=len({tag.split('/')[-1]for tag in tags}),test_draws=9,
                 **attach('train_',t),**attach('test_',r),calls=t['calls']+54,tokens=t['tokens']+r['tokens'])
        return out,train,test
    def verify_archive(self):
        checked=0
        totals=Counter()
        with (OLD/'usage_report.csv').open()as f:
            for z in csv.DictReader(f):
                k=z['arm']
                if k not in ('set','opt') or z['experiment']not in ('simple-36-3','simple-72-3'):continue
                s,cap=int(z['seed']),int(z['cap'])
                top=self.stream(s,k,cap)[-1]
                assert top['draws']==int(z['train_draws'])
                for field in attach('train_',Counter()):
                    assert top[field]==int(z[field]),(s,k,cap,field,top[field],z[field])
                checked+=1
                totals[k,cap]+=top['train_tokens']
        assert checked==12
        return totals
if __name__=='__main__':
    b=Book()
    print('Checked all 12 archived branches',dict(b.verify_archive()))
    for s in c.SEEDS:
        for k in OPTS:
            for cap in c.BUDGETS:
                if (base(s)/'exports'/f'{k}-{cap}.json').exists():
                    z=b.stream(s,k,cap)[-1]
                    print(s,k,cap,z['draws'],z['train_tokens'],z['n_texts'])
