"""One Simple skill, three independent H1–H100 searches. H0 is reference only.

Use the Skill-S environment, python -B run.py prepare|run|audit.
Original 1A code, prompts, inputs, isolation, CPU lock and gateway are reused.
Each successful paid response is checkpointed before scoring.
"""
from pathlib import Path
import fcntl, hashlib, json, os, statistics as st, sys, time, shutil
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE=Path(__file__).resolve().parent
PAIR=HERE.parent/'experiment-1a-edit-best'
sys.path.insert(0,str(PAIR))
import paired as P
I,E=P.I,P.E
I.D=HERE
P._private.__globals__['ROOT']=HERE
SEED=91406
SKILL='simple'
DEPTH=100
FAMILIES=('tsp','cvrp','bp')
assert SEED not in I.NUMS and tuple(I.F)==FAMILIES and __debug__
assert P.READ(PAIR/'plan.json')['panels']==E.digest(E.CASES)
assert I.skills[SKILL]==P.ORIG['texts'][SKILL]
assert E.COUNTS==dict(design=28,selection=12)

def manifest():
    files=[Path(__file__),Path(P.__file__),Path(I.__file__),Path(E.__file__),Path(E.evaluation.__file__)]
    return dict(seed=SEED,skill=SKILL,text=I.skills[SKILL],family=list(FAMILIES),
        model=E.MODEL,temperature=.7,max_tokens=2200,depth=DEPTH,split=E.COUNTS,
        panel_digest=E.digest(E.CASES),max_paid_completions=300,failed_instance=-100,
        H0='Reference has score zero. Display only, never participates in search.',
        H1='Fresh draft from the same Simple skill in each family.',
        edits='H2 through H100 revise the previous best on 28 design instances. Rank by fewest failures, highest mean, earliest draft.',
        measurements='Every current draft and the retained draft on 28 design and 12 unseen selection cases. Only the 28 design scores enter requests and parent decisions.',
        endpoints='Report H1, H2, H5, H10, H20, H50, H100. Main extension comparison H20 to H100 on the 12 selection cases for the retained draft. No early stopping or seed replacement.',
        files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files})

def guard():
    if any((folder/'STOP').exists() for folder in [HERE,PAIR,P.BASE,E.ROOT]) or shutil.disk_usage(HERE).free<41*2**30:
        raise RuntimeError('Storage or STOP guard')
    I.health()

def get_path(f):
    return HERE/(f+'.json')

def rows(f):
    return I.read(get_path(f)) if get_path(f).exists() else []

def tag(f,h):
    return f'{SEED}/{SKILL}/{f}/{h}'

def payload(f,h,previous):
    return P.request((SEED,SKILL,f),h,previous)

def score(src,split,f):
    cases=E.CASES[split][I.F.index(f)::3]
    k=E.digest([src,split,f,cases])
    for root in [HERE,PAIR,E.ROOT]:
        p=root/'scores'/(k+'.json')
        if p.exists():
            v=I.read(p)
            assert len(v['scores'])==len(cases)
            return v
    return P.score(src,split,f)

def receipt(f,h):
    return I.read(HERE/'requests'/(tag(f,h)+'.json'))

def verify(f,z):
    assert len(z)<=DEPTH
    for h,t in enumerate(z,1):
        par=P.winner(z[:h-1])+1 if h>1 else None
        kept=P.winner(z[:h])+1
        assert (t['h'],t['parent'],t['kept'])==(h,par,kept)
        prev=z[par-1] if par else None
        req=payload(f,h,prev)
        P.check_record((SEED,SKILL,f),h,req,receipt(f,h),t['source'])
        assert t['selection']==z[kept-1]['current_selection']
        for split,field in [('design','design'),('selection','current_selection')]:
            cases=E.CASES[split][I.F.index(f)::3]
            k=E.digest([t['source'],split,f,cases])
            path=next(root/'scores'/(k+'.json') for root in [HERE,PAIR,E.ROOT] if (root/'scores'/(k+'.json')).is_file())
            data=I.read(path)
            refs=E.REFS[split][I.F.index(f)::3]
            actual=[100*(b/a['cost']-1) if 'cost' in a else E.INVALID for a,b in zip(data['raw'],refs)]
            assert len(actual)==E.COUNTS[split] and t[field]==actual==data['scores']

def chain(f):
    z=rows(f)
    for h in range(len(z)+1,DEPTH+1):
        guard()
        par=P.winner(z)+1 if z else None
        prev=z[par-1] if par else None
        req=payload(f,h,prev)
        src=E.strip_fence(I.call(tag(f,h),I.prompt(I.skills[SKILL],f,prev),req['seed']))
        P.check_record((SEED,SKILL,f),h,req,receipt(f,h),src)
        guard()
        v=score(src,'design',f)
        t=dict(h=h,parent=par,source=src,design=v['scores'],
            error=next((r['error'] for r in v['raw'] if 'error' in r),''))
        z.append(t)
        t['kept']=P.winner(z)+1
        guard()
        t['current_selection']=score(src,'selection',f)['scores']
        t['selection']=z[t['kept']-1]['current_selection']
        I.save(get_path(f),z)
        if h in (1,2,5) or h%10==0:
            print(time.strftime('%H:%M:%S'),f,h,'draft',round(st.mean(t['design']),3),'kept',t['kept'],'unseen',round(st.mean(t['selection']),3),flush=True)
    verify(f,z)

def audit():
    final={}
    for f in FAMILIES:
        z=rows(f)
        verify(f,z)
        assert len(z)==DEPTH
        final[f]=E.digest(z)
    ledger=[json.loads(line) for line in (HERE/'usage.jsonl').read_text().splitlines()]
    assert len(ledger)==len(set(r['path'] for r in ledger))==300
    for r in ledger:
        u=I.read(HERE/r['path'])['completion']['usage']
        assert r['input_tokens']==u['prompt_tokens'] and r['output_tokens']==u['completion_tokens']
    bill={k:sum(r[k] for r in ledger) for k in ('input_tokens','output_tokens')}
    report=dict(sha256=final,calls=len(ledger),**bill,**{'instance_scores':len(ledger)*40})
    I.lock(HERE/'complete.json',report)
    print('Verified',report,flush=True)

if __name__=='__main__':
    os.umask(0o077)
    action=sys.argv[1]
    assert action in ('prepare','run','audit')
    with open(HERE/'run.lock','a') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for d in ['scores','locks']:(HERE/d).mkdir(exist_ok=True)
        I.lock(HERE/'plan.json',manifest())
        for f in FAMILIES:
            verify(f,rows(f))
            assert payload(f,1,None)['messages'][1]['content']==I.prompt(I.skills[SKILL],f)
        print('Checked experiment manifest and existing drafts:',{f:len(rows(f)) for f in FAMILIES},flush=True)
        if action=='run':
            guard()
            I.connect()
            with ThreadPoolExecutor(max_workers=3) as pool:
                for fut in as_completed([pool.submit(chain,f) for f in FAMILIES]):fut.result()
        if action!='prepare':audit()
