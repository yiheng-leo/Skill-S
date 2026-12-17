"""Paired Experiment 1A. Only the draft chosen as the next parent changes.

Run with the project's Python and -B. 'prepare' verifies both records and model
request signatures without calling any model. 'run' fills only missing steps.
All new receipts, caches and checkpoints live next to this file.
"""
from pathlib import Path
import sys, os, json, time, hashlib, fcntl, threading, types, random, shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from statistics import fmean
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'fair-skill-study'/'diagnostics-dec14'
sys.path.insert(0,str(BASE))
import inner as I
E=I.env
READ=I.read
ORIG=READ(BASE/'inner-design.json')
I.D=HERE
N=20
JOBS=[(s,a,f) for s in ORIG['blocks'] for a in ORIG['texts'] for f in ORIG['families']]
assert len(JOBS)==90 and len(set(JOBS))==90 and N==ORIG['depth']
assert I.skills==ORIG['texts'] and I.NUMS==ORIG['blocks'] and list(I.F)==ORIG['families']
assert E.MODEL==ORIG['model'] and E.digest(E.CASES)==ORIG['panels']
assert hashlib.sha256((BASE/'inner.py').read_bytes()).hexdigest()==ORIG['runner']
assert hashlib.sha256((BASE/'plan.md').read_bytes()).hexdigest()==ORIG['protocol']
assert E.COUNTS=={'design':28,'selection':12} and E.INVALID==-100
if not __debug__:raise RuntimeError('Checks require normal Python assertions')
# Keep the shared bound on CPU workers and four total network slots.
# Use the same scorer with a private write cache and the original WASI CPU lock.
_private=types.FunctionType(E.scored.__code__,dict(E.scored.__globals__,ROOT=HERE),'private_score')
def score(src,split,f):
    cases=E.CASES[split][I.F.index(f)::3]
    key=E.digest([src,split,f,cases])
    cache=E.ROOT/'scores'/(key+'.json')
    v=READ(cache) if cache.is_file() else _private(src,split,f)
    assert len(v['scores'])==len(cases)
    return v
E.scored=score
def name(job):
    s,a,f=job
    return f'{s}/{a}/{f}'
def request(job,h,prev):
    s,a,f=job
    n=int(E.digest(['d14-inner-matched',s,f,h])[:7],16)
    return dict(model=E.MODEL,messages=[dict(role='system',content='Write a deterministic compact Python heuristic.'),
        dict(role='user',content=I.prompt(I.skills[a],f,prev))],seed=n,user='fair-study-'+str(n),temperature=.7,max_tokens=2200)
def old_req(job,h):
    return BASE/'requests'/'pilot'/name(job)/(str(h)+'.json')
def new_req(job,h):
    return HERE/'requests'/name(job)/(str(h)+'.json')
def source(r):
    return E.strip_fence((r['completion']['choices'][0]['message'].get('content') or '').strip())
def check_record(job,h,payload,r,src):
    assert r['request']==payload and r['signature']==E.digest(payload),(job,h,'request mismatch')
    assert source(r)==src,(job,h,'draft mismatch')
def winner(z):
    return max(range(len(z)),key=lambda i:I.key(z[i]))
def target(job):return HERE/'best'/(name(job)+'.json')
def save(job,z):
    p=target(job);p.parent.mkdir(exist_ok=True,parents=True)
    I.save(p,z)
def tcopy(v,h,parent,r):
    return dict(v,iteration=h,parent=parent,shared=True,request_hash=r['signature'])
def init():
    if shutil.disk_usage(HERE).free<41*2**30:raise RuntimeError('Storage guard')
    plan={'source':'../fair-skill-study/diagnostics-dec14','original_plan_digest':E.digest(ORIG),
          'panels':ORIG['panels'],'model':E.MODEL,'seeds':I.NUMS,'families':list(I.F),'skills':list(I.skills),'drafts':20,
          'method':'H1 and H2 paired. From H3 edit the draft with fewest design failures, then best mean design score, then earliest.',
          'sharing':'Reuse original completion only for identical request including task, prior code, feedback, sampling settings and requested seed.',
          'comparisons':'All cells. Current design mean at every H. Primary retained selection at H20 vs identical H2 and paired latest H20. Report failures, actual calls and sample SD over seeds. No held-out feedback.',
          'max_per_run':1800,'failed_map':-100,'split':E.COUNTS,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    I.lock(HERE/'plan.json',plan)
    paths={}
    for job in JOBS:
        z=READ(BASE/'pilot'/(name(job)+'.json'))
        assert len(z)==20
        seq=[]
        for k,t in enumerate(z):
            h=k+1
            assert len(t['design'])==28 and len(t['selection'])==12 and t['kept']==winner(z[:h])+1
            rq=READ(old_req(job,h))
            check_record(job,h,request(job,h,z[k-1] if k else None),rq,t['source'])
            if len(seq)==k:
                parent=winner(seq)+1 if k else None
                payment=request(job,h,seq[parent-1] if k else None)
                if rq['request']==payment:
                    seq.append(tcopy(t,h,parent,rq))
        assert len(seq)>=2
        if target(job).exists():
            cur=READ(target(job))
            assert cur[:len(seq)]==seq
        else:save(job,seq)
        paths[name(job)]={'sha256':E.digest(z),'shared_prefix':len(seq)}
    n=sum(v['shared_prefix'] for v in paths.values())
    I.lock(HERE/'verified.json',dict(tracks=paths,shared=n,max_new=1800-n))
    print('Verified all 1800 original requests. Identical starting drafts:',n,'Maximum new completions:',1800-n,flush=True)
def stopped():
    return (HERE/'STOP').exists() or (BASE/'STOP').exists() or shutil.disk_usage(HERE).free<41*2**30
def guard():
    if stopped():raise RuntimeError('Stopped by resource guard or STOP marker')
    I.health()
counter=0
counter_lock=threading.Lock()
def advance(item):
    global counter
    job,h=item
    s,a,f=job
    z=READ(target(job))
    if len(z)>=h:return
    assert len(z)==h-1 and h>2
    guard()
    parent=winner(z)+1
    prev=z[parent-1]
    payload=request(job,h,prev)
    old=READ(old_req(job,h))
    shared=old['request']==payload
    if shared:
        t=READ(BASE/'pilot'/(name(job)+'.json'))[h-1]
        t=dict(source=t['source'],design=t['design'],error=t['error'])
        meta=old
    else:
        t=I.one(I.skills[a],f,name(job)+'/'+str(h),payload['seed'],prev)
        meta=READ(new_req(job,h))
    check_record(job,h,payload,meta,t['source'])
    t.update(iteration=h,parent=parent,shared=shared,request_hash=meta['signature'])
    z.append(t)
    j=winner(z); t['kept']=j+1
    if j<h-1:
        t['selection']=z[j]['selection']
    else:
        src=t['source'] if any(v>E.INVALID for v in t['design']) else ''
        t['selection']=score(src,'selection',f)['scores']
    assert len(t['design'])==28 and len(t['selection'])==12
    save(job,z)
    with counter_lock:
        counter+=1
        if counter%20==0:print(time.strftime('%H:%M:%S'),h,'updated',counter,flush=True)
def run():
    init()
    for folder in ['scores','locks']:(HERE/folder).mkdir(exist_ok=True)
    guard()
    I.connect()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for h in range(3,21):
            jobs=[j for j in JOBS if len(READ(target(j)))<h]
            random.Random(91400+h).shuffle(jobs)
            futures=[pool.submit(advance,(job,h)) for job in jobs]
            try:
                for future in as_completed(futures):future.result()
            except BaseException:
                for fut in futures:fut.cancel()
                raise
            print(time.strftime('%H:%M:%S'),'All 90 through H'+str(h),'new model calls',sum(v['calls'] for v in E.gateway().stats.values()),flush=True)
    verify()
def verify():
    meta=READ(HERE/'verified.json')['tracks']
    count=shared=0
    for job in JOBS:
        z=READ(target(job))
        ref=READ(BASE/'pilot'/(name(job)+'.json'))
        assert E.digest(ref)==meta[name(job)]['sha256']
        for k,t in enumerate(z):
            h=k+1
            par=winner(z[:k])+1 if k else None
            assert t['iteration']==h and t['parent']==par and t['kept']==winner(z[:h])+1
            req=request(job,h,z[par-1] if par else None)
            old=READ(old_req(job,h))
            assert t['shared']==(req==old['request'])
            receipt=old if t['shared'] else READ(new_req(job,h))
            check_record(job,h,req,receipt,t['source'])
            assert t['request_hash']==receipt['signature']
            assert len(t['selection'])==12 and len(t['design'])==28
            if t['kept']!=h:assert t['selection']==z[t['kept']-1]['selection']
            count+=1;shared+=int(t['shared'])
    print('Verified',count,'of 1800. Shared:',shared,'Fresh:',count-shared,flush=True)
    if count==1800:I.lock(HERE/'finished.json',dict(drafts=count,shared=shared,fresh=count-shared))
if __name__=='__main__':
    os.umask(0o077)
    with (HERE/'run.lock').open('a') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        {'prepare':init,'run':run,'verify':verify}[sys.argv[1]]()
