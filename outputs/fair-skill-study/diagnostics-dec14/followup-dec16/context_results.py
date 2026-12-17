"""Analysis only. Original context_check.py includes the file extension in its audit.
The trainer hashes the request tag, before it adds .json for storage. Keep the signed
trainer intact and use the clarified interface both for the run and its audit.
"""
from context_check import t,c,env,scoring,probe_summary,CONF,HERE,met,read,root,home,sign,lookup,np
import hashlib,json,sys

def audit_inputs(s):
    env.evaluation.TASKS=t.interface(True)
    expected=t.common_info(t.plan(s)[-1]in ('prior','transfer'))+'\n\n'
    checked={}
    for name,folder in [('native',root(s)),('informed',home(s))]:
        bank={}
        for path in probe_summary.ledger(folder):
            if not path.startswith(f'requests/ops/{name}/{s}/'):continue
            spec=read(folder/path)
            req=spec['request']
            assert spec['signature']==hashlib.sha256(json.dumps(req,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            j=int(path.split('/')[4])
            prefix=read(home(s)/'informed'/str(j)/'protocol.json')['prefix']
            tag=f'ops/informed/{s}/{j}/'+prefix+'optimizer/'+path.split('/optimizer/',1)[1][:-5]
            assert path.endswith('.json') and tag not in bank
            assert req['seed']==int(env.digest(tag)[:7],16)
            content=req['messages'][-1]['content']
            assert content.startswith(expected)==(name=='informed')
            bank[tag]=req
        assert bank
        checked[name]=bank
    common=set(checked['native'])&set(checked['informed'])
    assert len(common)>=3
    same=0
    for key in common:
        x=checked['native'][key];y=checked['informed'][key]
        assert all(x[k]==y[k]for k in x if k!='messages')
        same+=int(x['messages'][:-1]==y['messages'][:-1] and
            expected+x['messages'][-1]['content']==y['messages'][-1]['content'])
    return dict(seed=s,native=len(checked['native']),informed=len(checked['informed']),matching_tags=len(common),unchanged_except_context=same)

def summary(s):
    env.evaluation.TASKS=t.interface(True)
    b=root(s)
    assert read(b/'design.json')==sign(s)
    docs=read(b/'frozen.json')
    refs,jobs=t.draw_keys(s,docs)
    grid=refs['native']
    assert len(jobs)==9 and read(b/'done.json')['refs']==refs
    data={}
    for tag,(j,doc) in jobs.items():
        z=read(b/'scored'/(env.digest(tag)+'.json'))
        imp=read(lookup(s,tag))
        assert imp['skill']==doc and z['stamp']==env.digest(imp) and z['selection']==imp['selection']
        data[tag]=z
    q,w=[np.array([[data[tag][k]for tag in g]for g in grid])for k in ('scores','selection')]
    result,fams=met.evaluate(q,w)
    ledger=probe_summary.ledger(b)
    other=probe_summary.ledger(home(s))
    charged={k:v for k,v in ledger.items()if k.startswith('requests/ops/')}
    own=set(charged)
    train=set()
    common=0
    earlier=0
    for j in range(3):
        hist=read(b/'native'/str(j)/'history.json')
        assert len(hist)==12 and hist[-1]['skill']==docs['native'][j]
        train.update(r['proposed_tag']for r in hist if r['proposed_tag'])
        peer=f"requests/ops/informed/{s}/{j}/"+read(home(s)/'informed'/str(j)/'protocol.json')['prefix']
        expected=t.common_info(t.plan(s)[-1]in ('prior','transfer'))+'\n\n'
        for k in charged:
            if not k.startswith(f"requests/ops/native/{s}/{j}/"):continue
            match=peer+'optimizer/'+k.split('/optimizer/',1)[1]
            req=read(b/k)['request']
            assert not req['messages'][-1]['content'].startswith(expected)
            assert req['seed']==int(env.digest(match.removeprefix('requests/').removesuffix('.json'))[:7],16)
            if match in other:
                second=read(home(s)/match)['request']
                assert req['seed']==second['seed'] and second['messages'][-1]['content'].startswith(expected)
                common+=1
                earlier+=int(second['messages'][-1]['content']==expected+req['messages'][-1]['content'])
    assert 3<=len(train)<=36
    for tag in train|set(jobs):
        path=lookup(s,tag).parents[4]
        for f in met.F:
            for n in (1,2):
                key=f'requests/{tag}/inner/{f}/{n}.json'
                if path==b:
                    own.add(key);charged[key]=ledger[key]
                else:charged[key]=other[key]
    assert set(ledger)==own
    budget=probe_summary.tokens(charged,charged)
    physical=probe_summary.tokens(own,ledger)
    otherfields={f+'_set':r[0]['set']for f,r in zip(met.F,fams)}
    return dict(seed=s,**result,**otherfields,**budget,train_draws=len(train),tokens=budget['total_tokens'],
                identical_operator_tags=common,matched_inputs=earlier,paid_calls=len(own),paid_tokens=physical['total_tokens'])
def analyze():
    done=[s for s in CONF if (root(s)/'done.json').exists()]
    if '--final'in sys.argv:assert done==list(CONF)
    if not done:return print('pending')
    rows=[summary(s)for s in done]
    audits=[audit_inputs(s)for s in done]
    scoring.out('context_inputs',audits)
    stats=list(scoring.subsets([dict(method='native',**a)for a in rows],('method',)))
    data=list(__import__('csv').DictReader((HERE/'tables/confirm_seeds.csv').open()))
    pairs=[]
    for arm in ('informed',t.plan(done[0])[-1]):
        by={int(v['seed']):v for v in data if v['method']==arm}
        for k in (*met.KEYS,'tokens','tsp_set','cvrp_set','bp_set'):
            pairs.append(dict(first=arm,second='native',metric=k,**met.paired([float(by[r['seed']][k])-r[k]for r in rows])))
    scoring.out('context_seeds',rows);scoring.out('context_summary',stats);scoring.out('context_pairs',pairs)
    print(done,*(f"{k} {stats[0][k]:.3f}"for k in ('set','gain','held_gain','tokens')))

if __name__=='__main__':analyze()
