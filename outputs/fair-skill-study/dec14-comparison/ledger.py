"""Attributable tokens per method, fresh request totals at extension level. No prompts exported."""
from common import *
from functools import lru_cache
from itertools import product
from collections import Counter
@lru_cache(None)
def charge(tag):
    q=read(ROOT/'calls'/(tag+'.json'))
    sig=hashlib.sha256(json.dumps(q['request'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    assert q['signature']==sig and q['request']['model']==env.MODEL
    u=q['completion']['usage']
    a,b=u['prompt_tokens'],u['completion_tokens']
    return dict(calls=1,inputs=a,outputs=b,tokens=a+b)
def inner(t):
    return [f'{t}/inner/{f}/{j}'for f,j in product(env.FAMILIES,(1,2))]
def total(tags):
    c=Counter()
    for t in tags:c.update(charge(t))
    return dict(c)
def blind_tags(a,s):
    return [f'{NS}/blind/{a}/{s}/{k}/{n}'for k,u in enumerate(read(HERE/'choices'/a/f'{s}.json')['retries'])for n in range(min(1,u)+1)]
def train_tags(a,s,validate=True):
    log=[];ops=[];skips=[];init=0
    for j in range(3):
        p=HERE/'train'/a/str(s)/str(j)/'final.json'
        if validate:assert p.exists()
        if not p.exists():continue
        x=read(p);assert len(x['log'])==12
        init+=1
        for k,row in enumerate(x['log']):
            if 'skipped' in row:skips.append(row['skipped']);continue
            t=row['tag']
            assert t==(f'{NS}/train/{a}/{s}/{j}/eval{k:02d}' if k else f'fair-confirm-common/{s}/initial/{j}')
            assert digest(read(ROOT/'records'/(t+'.json'))['skill'])==row['sha']
            log.extend(inner(t))
        ops += [f'{NS}/train/{a}/{s}/{j}/ops/{label}' for label in x['asks']]
    return log,ops,skips
def train_ledger(a,seeds):
    logs=[];ops=[];skips=[]
    for s in seeds:
        l,o,k=train_tags(a,s)
        logs+=l;ops+=o;skips+=k
    assert len(logs)//6+len(skips)==len(seeds)*36
    return dict(train=total(logs+ops),heuristic=total(logs),operator=total(ops),skips=dict(Counter(skips)),used=len(logs)//6,cap=len(seeds)*36)
def full():
    out={};tags=set()
    old=read(BASE/'costs.json')['per_method_including_shared']
    prev=set(read(BASE/'frozen.json')['jobs'])
    for a in ARMS:
        arm=out[a]={}
        if a in ('joint','native'):arm.update(train=old[a]['train'],used=216 if a=='joint' else 211,cap=216)
        else:
            arm.update(train_ledger(a,SEEDS))
            for s in SEEDS:
                l,o,k=train_tags(a,s)
                tags.update(t for t in l+o if t.startswith(NS+'/'))
        tests=[];blind=[]
        for s in SEEDS:
            blind+=blind_tags(a,s)
            for g in mapping(a,s):
                for t in g:
                    tests.extend(inner(t))
                    if t not in prev:tags.update(inner(t))
        tags.update(blind)
        arm.update(test=total(tests),blind=total(blind))
        if a in ('joint','native'):assert arm['test']==old[a]['test']
        arm['train_test']=arm['train']['tokens']+arm['test']['tokens']
        assert arm['test']['calls']==324
    physical=total(sorted(tags))
    actual={}
    with open(ROOT/'usage.jsonl') as stream:
        for L in stream:
            if ('calls/'+NS+'/') not in L and 'calls/lace-rounds-v1-test/' not in L:continue
            r=json.loads(L)
            t=r['path'][6:-5]
            if t in tags:
                assert t not in actual
                actual[t]=r['input_tokens']+r['output_tokens']
                assert actual[t]==charge(t)['tokens']
    assert set(actual)==tags and sum(actual.values())==physical['tokens']
    data={'attributed':out,'new_physical':physical}
    write(HERE/'tokens.json',data)
    return data
if __name__=='__main__':
    if (HERE/'complete.json').exists():print(json.dumps(full(),indent=1))
    else:
        for a in ARMS:
            jobs=[s for s in SEEDS if (HERE/'choices'/a/f'{s}.json').exists()]
            print(a,'committed blind',jobs,total([k for s in jobs for k in blind_tags(a,s)]))
            if a in ('trace','evo'):
                tr=[s for s in SEEDS if (HERE/'trained'/a/f'{s}.json').exists()]
                if tr:print(a,tr,train_ledger(a,tr))

