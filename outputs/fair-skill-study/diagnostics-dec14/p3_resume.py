"""Resume non-SkillOpt P3 workers only after both blocked on invalid intermediate patches.
The original worker processes its independent SkillOpt queue and then surfaces its error.
This script never writes the SkillOpt result or scores a fresh panel.
"""
from outer import *
from statistics import fmean
from unittest.mock import patch
PLAN=D/'intermediate-policy.json'
_report='Invalid intermediate merge, no patches dropped'
orig=et_runner._trace
def audit(ctx,module,ids):
    label=ids[-1]
    assert label.startswith('reduce-') and label.endswith('-repair')
    l=int(label.split('-')[2])
    receipts=[D/'requests'/(ctx.harness.key+'/'+ctx.prefix+'/ops/'+name+'.json')for name in ids[-2:]]
    assert len(receipts)==2 and all(p.is_file() for p in receipts)
    raw=[read(p)['completion']['choices'][0]['message']['content']or'' for p in receipts]
    state=read(ctx.folder/'trace-history.json')
    allowed=[t['id']for t in state['traces']if t['status']=='included'][32*l:32*l+32]
    reasons=[]
    for t in raw:
        try:
            obj=module._object(t)
            module._operation(obj,ctx.start,merged=True)
            support=obj.get('support')
            if not isinstance(support,list) or not support or any(s not in allowed for s in support):
                raise ValueError('Evidence outside batch')
        except (ValueError,RecursionError) as e:
            reasons.append(str(e)[:160])
    assert len(reasons)==2
    a=dict(status='invalid-intermediate',labels=ids[-2:],receipts=[str(p.relative_to(D))for p in receipts],
           errors=reasons,consumed=len(ctx.log),original_state_hash=env.digest(state),edits_unchanged=False)
    # Diagnostic only. Check equivalence of successive appends without
    # using the repaired content to generate any candidate in this run.
    try:
        obj=module._object(raw[-1])
        a['reason_length']=len(obj.get('reasoning',''))
        a['edits']=len(obj['edits'])
        a['support_ok']=bool(obj.get('support'))and all(x in allowed for x in obj['support'])
        if a['edits']>1 and all(e.get('op')=='append_to_section'for e in obj['edits']):
            current=ctx.start
            for e in obj['edits']:
                # A placeholder reason is used only to check the edit contents
                # independently of the separate reasoning length restriction.
                _,current=module._operation(dict(reasoning='check',edits=[e]),current,merged=True)
            e=dict(obj['edits'][0],content='\n'.join(e['content'].strip()for e in obj['edits']))
            _,joint=module._operation(dict(reasoning='check',edits=[e]),ctx.start,merged=True)
            a['edits_unchanged']=joint==current
    except (ValueError,KeyError,TypeError,RecursionError):pass
    return state,a
def complete(ctx,module):
    try:return orig(ctx,module)
    except ValueError as exc:
        if str(exc)!=_report:raise
        if ctx.budget!=24 or len(ctx.log)!=18 or ctx.arm!='trace':raise
        state,a=audit(ctx,module,ctx.asks)
        assert not state['proposals'] and len(state['records'])==18
        ctx.save('intermediate-failure',a)
        print('flagged failed reduction',ctx.seed,ctx.slot,a['errors'],flush=True)
        for _ in range(6):
            rec=ctx.evaluate(ctx.start)
            state['proposals'].append(dict(skill=ctx.start,patch=None,support=[],tag=rec['tag'],
                score=fmean(rec['selection']),eligible=False))
        state['issues'].append(dict(label=a['labels'][-1],reason='Invalid shared intermediate merge. Six ineligible identity candidate checks.'))
        state.update(status='failed-merges',failed_intermediate=True,winner=0,selected_score=state['starter_score'])
        ctx.save('trace-history',state)
        return ctx.start
def audit_known():
    for seed,slot in [(91501,1),(91502,2)]:
        h=Env('trace',seed,'simple',72,3,slot)
        f=Q/'runs'/str(seed)/'simple'/'trace'/'b72-k3'/str(slot)
        mod=et_runner._adapter('trace')
        ctx=et_runner._Context(h,'trace',seed,slot,skills['simple'],f,24,mod)
        ctx.log=read(f/'events.json')['slots']
        label='reduce-1-'+str(1 if seed==91501 else 0)
        _,a=audit(ctx,mod,[label,label+'-repair'])
        print(seed,slot,a['errors'],a.get('edits'),a.get('edits_unchanged'),a.get('reason_length'),a.get('support_ok'))
if __name__=='__main__':
    freeze()
    audit_known()
    if '--check' in sys.argv:sys.exit()
    with (D/'p3resume.lock').open('a') as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        lock(PLAN,dict(source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            rule='P3 only. Amendment after two intermediate validator failures, before any 72-budget readout. The pre-existing invalid-merge policy for final candidates now covers a failed shared intermediate reduction. After both permitted attempts fail, preserve the unmodified evidence and receipts, make the six dependent candidates ineligible, score the unchanged starter for their six positions, and return the starter. No extra attempts, joins, edits or invented citations. Label failures and keep in headline. Assessment of the text concatenation is an offline check only. Any format recovery must be reported separately.',
            observed=[[91501,1],[91502,2]]))
        connect()
        jobs=[(s,'simple',72,3,a) for s in SEEDS for a in ARMS]
        random.Random(105).shuffle(jobs)
        pending=[t for t in jobs if t[-1]!='opt']
        def worker(js):
            for j in js:training(j)
        with patch.object(et_runner,'_trace',complete):
            with ThreadPoolExecutor(2)as pool:
                fs=[pool.submit(worker,part)for part in [pending[::2],pending[1::2]]]
                for fut in as_completed(fs):fut.result()
        print('P3 non-native workers done',flush=True)
