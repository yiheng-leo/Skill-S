"""Post hoc reading of one difficult seed. Score the same 9 programs on all 40 original streams.
Only the existing WASI evaluator runs generated code. No fitting, no model calls.
"""
from types import SimpleNamespace
import os,time,statistics
import trial as t,scoring
from trial import read,c,env,st,HERE
def replay(case,actions):
    cost=env.evaluation.replay_cost(case,actions)
    assert len(actions)==len(case['items']) and case['capacity']==100
    free=[];opened=0;possible=0
    for a,item in zip(actions,case['items'],strict=True):
        ids=[i for i,cap in enumerate(free)if cap>=item]
        assert type(a)==int and 0<=a<=len(ids)
        possible+=bool(ids)
        if a==len(ids):
            opened+=bool(ids)
            free.append(100-item)
        else:free[ids[a]]-=item
    assert cost==len(free)and min(free)>=0
    return dict(bins=len(free),opened=opened,possible=possible,actions=' '.join(map(str,actions)))
def export():
    s=91706
    t.guard();t.verify()
    frozen=read(t.home(s)/'frozen.json')
    done=read(t.home(s)/'end.json')
    assert done['frozen']==env.digest(frozen)
    panel=t.panel(s)
    cases=panel[80:]
    assert len(cases)==40 and cases[0]['items'][:2]==[30,16]
    assert all(k['family']=='bp' and k['capacity']==100 for k in cases)
    state=t.state(s,'transfer')
    ids=state['rounds'][-1]['ids']
    assert ids==['s02','s14','s15']
    execute=st._bind(env.execute,evaluation=SimpleNamespace(replay_cost=replay))
    rows=[]
    for i,block in enumerate(done['refs']['transfer'],1):
        member=next(z for z in state['members']if z['id']==ids[i-1])
        skill=member['skill'];assert skill==frozen['docs']['transfer'][i-1]
        if i in (1,3):
            plain=skill.replace(chr(96),'')
            assert 'score = -1.0' in plain and 'Else: score = -rem' in plain
        for j,tag in enumerate(block,1):
            imp=read(t.record(s,tag))
            assert imp['skill']==skill
            old=read(t.home(s)/'scored'/(tag.replace('/','_')+'.json'))
            assert old['panel']==env.digest(panel)and old['implementation']==env.digest(imp)
            vals=[]
            for k in range(0,40,8):
                t.guard()
                vals.extend(execute(imp['sources']['bp'],cases[k:k+8]))
                time.sleep(.08)
            for k,(case,got) in enumerate(zip(cases,vals,strict=True)):
                trace=got['cost']
                baseline=env.evaluation.reference_cost(case)
                score=100*(baseline/trace['bins']-1)
                assert abs(score-old['scores'][80+k])<1e-8
                rows.append(dict(seed=s,method='transfer',slot=i,training_id=ids[i-1],draw=j,case=k+1,
                    instance=case['id'],reference=baseline,score=score,draft=imp['selected']['bp'],**trace))
            print('Checked',ids[i-1],j,rows[-40]['actions'].split()[:2],round(statistics.mean(d['score']for d in rows[-40:]),2),flush=True)
    assert len(rows)==360
    scoring.out('packing_example',rows)
if __name__=='__main__':
    os.umask(0o077)
    export()

