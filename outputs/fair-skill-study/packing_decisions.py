"""Replay design actions inside the shared WASI scorer. No calls, no test input or code changes."""
import json,time
from collections import Counter
from unittest.mock import patch
from pathlib import Path
from assess import ROOT,read,digest,write
from forward_skill import env,OUT,disk_guard
targets=read(OUT/'proposal-diagnostics.json')['CS-bp']
cases=env.CASES['design'][2::3]
def trace(source):
    cache=OUT/'bp-replay'/(digest([cases,source])+'.json')
    if cache.exists():return read(cache)
    disk_guard()
    assert source.strip() and time.time()-(ROOT/'wiki-study/resources/latest.json').stat().st_mtime<140
    original=env.evaluation.replay_cost
    rows={}
    def collect(case,actions):
        score=original(case,actions)
        assert len(actions)==len(case['items'])
        free=[];optional=0;route=[]
        for raw,item in zip(actions,case['items']):
            eligible=[i for i,b in enumerate(free) if b>=item]
            if raw==len(eligible):
                optional+=int(bool(eligible))
                chosen=len(free)
                free.append(case['capacity'])
            else:chosen=eligible[raw]
            free[chosen]-=item
            route.append(chosen)
        assert len(free)==score
        rows[case['id']]=dict(actions=digest(route),count=score,early=optional)
        return score
    with patch.object(env.evaluation,'replay_cost',collect):
        raw=env.execute(source,cases)
    assert len(raw)==len(cases)
    result=[rows.get(c['id']) for c in cases]
    write(cache,result)
    return result
def outcome(r):
    a=read(ROOT/'records'/(r+'.json'))
    if not a['sources']['bp']:
        assert all(v==-100 for v in a['design'][2::3]);return [None]*28
    traj=trace(a['sources']['bp'])
    for row,orig,ref in zip(traj,a['design'][2::3],env.REFS['design'][2::3]):
        assert (row is None and orig==-100) or abs(100*(ref/row['count']-1)-orig)<1e-8
    return traj
summary=Counter();rows=[]
for t in targets:
    seed=t['seed']
    ms={m['id']:m for m in read(OUT/f'seed-{seed}/set/state.json')['members']}
    counts=Counter()
    for new,old in zip(ms[t['id']]['tags'],ms[t['parent']]['tags']):
        for a,b in zip(outcome(new),outcome(old)):
            if a is None or b is None:counts['invalid']+=1;continue
            if a['early']:counts['early']+=1
            if a['actions']==b['actions']:counts['identical']+=1
            elif a['count']==b['count']:counts['tie']+=1
            elif a['count']<b['count']:counts['win']+=1
            else:counts['loss']+=1
    summary.update(counts)
    summary['no_act_change']+=int(counts['identical']==56)
    summary['act_change_tie']+=int(counts['tie']>0 and t['same_scores'])
    summary['has_early']+=int(counts['early']>0)
    rows.append(dict(**t,results=counts))
assert sum(summary[k] for k in ['identical','tie','win','loss','invalid'])==30*56
print(summary)
write(OUT/'bp-decisions.json',dict(summary=summary,details=rows))
