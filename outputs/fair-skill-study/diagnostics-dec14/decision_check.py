"""Audit held-out action sequences. No model calls. Execute candidates only in WASI."""
from inner import *
from clarify import canonical,binscore
from pilot_scores import tree
from collections import Counter
from functools import lru_cache
def literal(f):
    rows=[]
    for case in env.CASES['selection'][F.index(f)::3]:
        moves=[]
        env.evaluation.objective(case,binscore if f=='bp' else canonical,record=moves)
        rows.append(env.digest(moves))
    return rows
@lru_cache(maxsize=1000)
def replay(f,src):
    health()
    idx=F.index(f)
    cases=env.CASES['selection'][idx::3]
    ids={v['id']:i for i,v in enumerate(cases)}
    traces=[None]*len(cases)
    original=env.evaluation.replay_cost
    def capture(case,actions):
        cost=original(case,actions)
        traces[ids[case['id']]]=env.digest(actions)
        return cost
    # Local observer only. Actual replay and validation still use the untouched evaluator.
    try:
        env.evaluation.replay_cost=capture
        rows=env.execute(src,cases)
    finally:env.evaluation.replay_cost=original
    scores=[100*(ref/r['cost']-1) if 'cost' in r else -100 for r,ref in zip(rows,env.REFS['selection'][idx::3],strict=True)]
    assert all((a is None)==(b==-100) for a,b in zip(traces,scores))
    return traces,scores
def same(x,y):return all(abs(a-b)<1e-8 for a,b in zip(x,y,strict=True))
def clarity():
    assert (D/'clarify-result.json').is_file()
    out={}
    for f in F:
        ref=literal(f)
        for arm in ('old','clear'):
            counts=Counter()
            matches=[]
            for s in range(91701,91725):
                a=read(D/f'clarify/{s}-{arm}-{f}.json')
                job=read(D/f'requests/clarify/{s}/{arm}/{f}/{a["chosen"]}.json')
                src=env.strip_fence(job['completion']['choices'][0]['message']['content'] or '')
                trace,scores=replay(f,src)
                counts['different_rerun']+=not same(scores,a['selection'])
                counts['failed']+=None in trace
                counts['match']+=trace==ref
                counts['same_cases']+=sum(x==y for x,y in zip(trace,ref))
                if trace==ref:matches.append(s)
            out[f+'-'+arm]=dict(counts=counts,matched=matches)
            print(f,arm,dict(counts),flush=True)
    save(D/'decision-clarity.json',out)
def pilot():
    assert (D/'inner-done.json').is_file() and (D/'words/finished.json').is_file()
    out=[]
    for a in [*skills,'A-drop','B-drop']:
        for f in F:
            for s in NUMS:
                p=(D/f'words/drop/{s}/{a[0]}/{f}.json' if 'drop' in a else D/f'pilot/{s}/{a}/{f}.json')
                z=read(p)
                for i,j in [(1,2),(2,20)]:
                    row=dict(text=a,family=f,seed=s,first=i,last=j)
                    x,y=z[i-1],z[j-1]
                    t,u=replay(f,x['source']);v,w=replay(f,y['source'])
                    row.update(code_changed=x['source']!=y['source'],syntax_changed=tree(x['source'])!=tree(y['source']),
                        errors_first=t.count(None),errors_last=v.count(None),same_scores=same(u,w),
                        same_actions=t==v,action_diff_cases=sum(b!=c for b,c in zip(t,v)),kept_after=z[j-1]['kept']>i,
                        current_first=st.mean(u),current_last=st.mean(w),retained_first=st.mean(x['selection']),retained_last=st.mean(y['selection']))
                    out.append(row)
        for i in (1,2):
            pairs=[r for r in out if r['text']==a and r['first']==i]
            valid=[r for r in pairs if r['errors_first']==r['errors_last']==0]
            print(a,i,len(valid),'changed action',sum(not r['same_actions'] for r in valid),'score',sum(not r['same_scores'] for r in valid),'new incumbent',sum(r['kept_after'] for r in pairs),flush=True)
    save(D/'decision-pilot.json',out)
if __name__=='__main__':
    {'clarity':clarity,'pilot':pilot}[sys.argv[1]]()

