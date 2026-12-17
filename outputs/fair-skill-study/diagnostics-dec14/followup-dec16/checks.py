"""No-cost invariant tests on archived inputs only. This never creates study outcomes."""
from unittest.mock import patch
from copy import deepcopy
import statistics
import trial as t,scoring,proposal
import numpy as np
from trial import c,env,st
def prompt_test():
    tested=0
    for s in t.DEV:
        state=t.state(s,'set')
        members=state['members'][:18]
        for var in t.VAR:
            h=proposal.Env(s,var)
            for i,m in enumerate(members[1:],1):
                g=i//3
                prior=[members[int(y[1:])-1]for y in state['rounds'][g-1]['ids']]if g else []
                def offline(tag,p,num,system,temp,limit,**kw):
                    assert f'/{s}/0/set/{s}/{i:02d}/propose' in tag
                    assert num==int(env.digest(f'ops/d14-simple-set-3/{s}/0/set/{s}/{i:02d}/propose')[:7],16)
                    assert limit==1680 and temp==.45 and system==proposal.SYSTEM
                    assert 'Return the edits as JSON'not in p and 'numbered text'not in p
                    assert '350 to 4400'not in p and 'changes as JSON' not in p
                    assert 'validation score'not in p and 'confirm-'not in p
                    assert all(v in p for v in h.evaluation.TASKS.values())
                    assert ('lowest scores after' in p)==(var=='transfer')
                    assert (proposal.PRIOR in p)==(var in ('prior','transfer'))
                    return 'A test skill.\n# Valid title containing CVRP.'
                with patch.object(c.inner,'call',offline):
                    op,pids,doc=proposal.candidate(h,f'set/{s}/{i:02d}',s,t.S0,i,prior,members[:i])
                assert (op,pids)==(m['operator'],m['parents'])
                assert doc.endswith('CVRP.')
                tested+=1
        q=[k for m in members[:5]for k in m['cache_tags']][:9]
        for typ in ('set','opt'):
            ctr=scoring.costs(s,typ,q)[0]
            assert ctr['test_draws']==9 and 25<=ctr['train_draws']<=36
        t.active=s
        with patch.object(t,'guard',lambda:None),patch.object(c,'BASEIMPL',side_effect=AssertionError('unexpected live work')):
            for j in (0,1):
                assert t.implementation(s,'train',j,t.S0)['tag']==q[j]
    print('OK prompts, parents, cache and receipts',tested)
def adapter_test():
    def offline(tag,p,num,system,temp,limit,**kw):
        assert tag.startswith('ops/informed/91701/1/') and p.endswith('marker')
        assert proposal.PRIOR in p and all(v in p for v in env.evaluation.TASKS.values())
        return 'ok'
    with patch.object(c.x,'call',offline):
        assert t.Informed(91701,1,True).llm('diagnostic','marker',max_tokens=700,temperature=.3)=='ok'
    assert proposal.PRIOR not in t.common_info(False)
    assert not set(t.DEV)&set(t.CONF)
    x=np.random.default_rng(424).uniform(-100,30,(3,3,120))
    y=np.random.default_rng(432).uniform(-10,30,(3,3,36))
    r=t.metrics_abc.evaluate(x,y)[0]
    assert abs(r['set']-x.mean(1).max(0).mean())<1e-9
    arr=x.mean(1).reshape(3,3,40)
    assert abs(r['fixed']-arr.mean(-1).max(0).mean())<1e-9
    z=t.metrics_abc.evaluate(np.tile(x[0:1],(3,1,1)),y)[0]
    assert abs(z['gain'])<1e-9
    assert t.draw_keys(91701,{'start':[t.S0]*3})[1].__len__()==9
    print('OK contexts, panel order and tied controls')
def selection_test():
    mock=[dict(method=n,set=i,held_set=i,held_gain=1,train_tokens=3)for i,n in enumerate(('start','set',*t.VAR))]
    assert scoring.decision(mock)['method']=='transfer'
    mock[-1]['held_gain']=-1
    assert scoring.decision(mock)['method']=='prior'
    mock[2]['held_gain']=mock[3]['held_gain']=0
    assert scoring.decision(mock)['method']=='transfer'and not scoring.decision(mock)['screen']
    print('OK development choice and fallback rule')
if __name__=='__main__':
    print('Distinct rows across known panels',t.verify()['data_cases'])
    prompt_test();adapter_test();selection_test()


def prewrite_test():
    import blind
    for s in t.DEV:
        docs={m:t.read(c.base(s)/'exports'/f'{m}-36.json')for m in ('set','opt')}
        docs['start']=[t.S0]*3
        a=blind.learn(t,s,{'docs':docs})
        for key,pol in a['weights'].items():
            assert set(pol)=={'one_family','one_near','all_family','all_near'}
            for n,z in pol.items():
                assert np.allclose(np.asarray(z).sum(0),1)
                if key=='start':assert np.allclose(z,1/3)
            assert np.allclose(np.array(pol['one_near'])[:,80:],np.array(pol['one_family'])[:,80:])
        assert blind.visible({'family':'bp'})==()
        ascores=np.arange(3*3*120,dtype=float).reshape(3,3,120)
        r=blind.evaluate(a['weights']['start'],ascores)
        assert abs(r['one_near']-ascores.mean())<1e-9
    print('OK pre-implementation policy, equal ties, hidden stream')
if __name__=='__main__':prewrite_test()

def interface_test():
    import json
    prev=dict(env.evaluation.TASKS)
    for enable in (False,True):
        with patch.object(env.evaluation,'TASKS',t.interface(enable)):
            for f in c.inner.F:
                h=c.x.Env('set',t.CONF[0],'simple',36,3,0)
                for note in (None,dict(source='pass',design=[0.0]*28,error='')):
                    msg=c.inner.prompt(t.S0,f,note)
                    assert msg.startswith(h.evaluation.TASKS[f]+'\n'+h.evaluation.CONTRACT)
                    assert (t.FACTS[f] in msg)==enable
                assert (t.FACTS[f] in t.common_info(True))==enable
    assert prev==env.evaluation.TASKS
    print('OK shared interface for both drafts and both skill writers')
if __name__=='__main__':interface_test()

def replay_training_test():
    # Recreate the live search end-to-end using the archived inputs and outputs of one
    # budget-36 run. A temporary directory contains these test files only. No gateway.
    import tempfile
    from pathlib import Path
    s=t.DEV[0]
    q=t.state(s,'set')
    class Archived(proposal.Env):
        def evaluate(self,tag,skill,mode='sequential'):
            j=c.x.ordinal(tag,'set',0,3)
            code=q['members'][j//2]['cache_tags'][j%2]
            r=t.read(c.cached(s,code))
            assert r['skill']==skill
            return dict(r,tag=tag,cache_tag=code)
    def archived(tag,prompt,num,system,temp,lim,**kw):
        i=int(tag.split('/')[-2])
        return q['members'][i]['skill']
    with tempfile.TemporaryDirectory(prefix='skills-offline-') as tmp,patch.object(c.inner,'call',archived):
        for var in t.VAR:
            h=Archived(s,var)
            path=Path(tmp)/var
            v=proposal.run(h,s,t.S0,path,36)
            assert v==q['rounds'][5]['texts']
            assert proposal.run(h,s,t.S0,path,36)==v
            for i,r in enumerate(t.read(path/'state.json')['rounds']):
                for k in ('selection','design','merit','ids','distinct_count'):
                    assert r[k]==q['rounds'][i][k]
    print('OK full local replay through generation 5 and exact resume in three pilot arms')
if __name__=='__main__':replay_training_test()
