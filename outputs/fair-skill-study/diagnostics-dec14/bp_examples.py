"""Paired follow-up. Leave skill training, comparison and prior logs untouched."""
from inner import *
from clarify import texts as prior, binscore
from assess import make_panel
from collections import Counter
from functools import lru_cache
import math
dst=D/'examples'
seeds=list(range(91801,91825))
def example(pair):
    i,j=pair
    bins=(i,j,10)
    costs=[]
    for k in [0,1]:
        a=list(bins)+[0]
        a[k]-=3
        a.sort()
        costs.append(max(y-x for x,y in zip(a,a[1:])))
    correct=binscore(3,bins)
    assert correct.index(1)==costs.index(min(costs)) and costs[0]!=costs[1]
    return f'For x=3, bins={bins}, the gaps G for used options 0 and 1 are {costs[0]} and {costs[1]}. Output {correct}.'
def add(ex):
    return prior['clear']+'\nCheck your decisions on these examples before returning code.\n'+'\n'.join(map(example,ex))
arms=dict(old=prior['old'],clear=prior['clear'],ordinary=add([(9,7),(7,8)]),contrast=add([(4,3),(7,3)]))
cases=[v for v in make_panel(env.benchmarks,panel_key='diagnostic-bp-examples-dec14-v1') if v['family']=='bp']
assert len(cases)==40
assert not set(tuple(x['items'])for x in cases)&set(tuple(x['items'])for k in env.CASES for x in env.CASES[k] if x['family']=='bp')
def optimal_actions(case):
    a=[]
    env.evaluation.objective(case,binscore,record=a)
    return env.digest(a)
refs=[env.evaluation.reference_cost(c)for c in cases]
actions=[optimal_actions(c)for c in cases]
@lru_cache(maxsize=200)
def audit(src):
    # Serial audit, only after the generation threads have terminated.
    health()
    original=env.evaluation.replay_cost
    ids={c['id']:i for i,c in enumerate(cases)}
    decisions=[None]*len(cases)
    def check(case,trace):
        v=original(case,trace)
        decisions[ids[case['id']]]=env.digest(trace)
        return v
    try:
        env.evaluation.replay_cost=check
        raw=env.execute(src,cases)
    finally:env.evaluation.replay_cost=original
    scores=[100*(r/row['cost']-1) if 'cost' in row else -100 for r,row in zip(refs,raw,strict=True)]
    return dict(matches=sum(x==y for x,y in zip(actions,decisions)),failures=decisions.count(None),mean=st.mean(scores),trace=env.digest(decisions))
def sample_one(job):
    s,a=job
    p=dst/f'{s}-{a}.json'
    if p.exists():return
    drafts=[]
    for n in [1,2]:
        seed=int(env.digest(['diagnostic-bp-examples',s,n])[:7],16)
        drafts.append(one(arms[a],'bp',f'examples/{s}/{a}/{n}',seed,drafts[-1] if drafts else None))
    keep=max(range(2),key=lambda j:key(drafts[j]))
    save(p,dict(keep=keep,source=drafts[keep]['source'],design=[j['design']for j in drafts]))
def main():
    dst.mkdir(exist_ok=True)
    lock(dst/'protocol.json',dict(seeds=seeds,texts=arms,panel=env.digest(cases),model=env.MODEL,runner=env.digest(Path(__file__).read_text()),
     note='Exploratory follow-up to errors in 917xx. Training unchanged. New 24 paired seeds, 28 design cases, 2 drafts, holdout of 40 new BP streams. Retain by design only. Primary measure: how many implementations reproduce all 40 action sequences of the intended policy? Compare contrast vs ordinary paired per seed. Both give two equal-length worked examples with opposite winning positions. In ordinary examples ignoring the fresh slot in gap calculation or just using Best Fit gives correct choices. Contrast 1 exposes ignoring fresh, contrast 2 exposes Best Fit. Secondary checks: old vs clarification, raw mean and SD vs Best Fit, failure counts. Fidelity and good performance are distinct.'))
    connect()
    order=[]
    for s in seeds:
        q=[(s,a) for a in arms]
        random.Random(s).shuffle(q);order.extend(q)
    with ThreadPoolExecutor(2) as pool:
        for i,_ in enumerate(pool.map(sample_one,order)):
            if (i+1)%16==0:print('Completed',i+1,'implementations',flush=True)
    out={}
    for a in arms:
        rows=[audit(read(dst/f'{s}-{a}.json')['source']) for s in seeds]
        out[a]=dict(matches=sum(z['matches']==40 for z in rows),mean=st.mean(z['mean'] for z in rows),
             sd=st.stdev(z['mean'] for z in rows),failed=sum(z['failures']>0 for z in rows),rows=rows)
        print(a,{k:v for k,v in out[a].items()if k!='rows'},flush=True)
    for a,b in [('contrast','ordinary'),('clear','old'),('contrast','clear')]:
        x=[int(i['matches']==40)-int(j['matches']==40) for i,j in zip(out[a]['rows'],out[b]['rows'])]
        w,l=x.count(1),x.count(-1)
        out[a+'-'+b]=dict(win=w,loss=l,difference=st.mean(x),exact_p=min(1,2*sum(math.comb(w+l,i)for i in range(min(w,l)+1))/2**(w+l)))
    save(dst/'summary.json',out)
if __name__=='__main__':
    with (D/'examples.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);main()

