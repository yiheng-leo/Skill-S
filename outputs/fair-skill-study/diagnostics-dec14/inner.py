"""Matched, checkpointed inner search. All code execution uses the original isolated WASI worker."""
from pathlib import Path
import sys,os,time,threading,statistics as st,fcntl,json,shutil,hashlib,random
from concurrent.futures import ThreadPoolExecutor
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
D=Path(__file__).resolve().parent
ROOT=D.parent
sys.path.insert(0,str(ROOT))
import fair_shared as env
from resource_guard import sample
from cityu import Gateway
from backend import _lock_file
from skill_s.experiment import save
F=env.FAMILIES
NUMS=list(range(91401,91406))
def read(p):return json.loads(Path(p).read_text())
def lock(p,z):
    if p.exists():
        if read(p)!=z:raise RuntimeError('Changed manifest: '+str(p))
    else:save(p,z)
# These two starter texts are frozen in the design file. No trial archive is required.
_frozen_texts=read(D/'inner-design.json')['texts']
old=[{'skill':_frozen_texts[k+'-strict']} for k in 'AB']
strict='Implement the following pseudocode faithfully even on revisions.'
flex='Treat the following pseudocode as a starting point. On revisions you may change specific decisions while preserving the guiding principle.'
skills={'minimal':'Design a feasible constructive heuristic that improves the stated objective. Decide how to do so.',
        'simple':'Take a feasible action with low immediate cost. If two options are close, prefer the one that leaves more useful choices for the remaining work. Only use visible information. Check that the decision is valid at the beginning and end.'}
for j,label in enumerate('AB'):
    doc=old[j]['skill']
    assert doc.count(strict)==1
    skills[label+'-strict']=doc
    skills[label+'-flex']=doc.replace(strict,flex)
mut=threading.RLock()
last=0
def health():
    global last
    if (D/'STOP').exists() or shutil.disk_usage(D).free < 40.25*2**30:raise RuntimeError('STOP or <40.25 GiB free')
    if time.monotonic()-last<18:return
    with mut:
        while time.monotonic()-last>=18:
            v=sample()
            v['paused']=v['idle']<22 or v['mem_pct']<18 or v['load1']>max(7,1.4*os.cpu_count())
            save(D/'resource.json',v)
            if (D/'STOP').exists() or v['free_GiB'] < 40.25:raise RuntimeError('STOP or low disk')
            if not v['paused']:
                last=time.monotonic()
                return
            print('cooling',v,flush=True)
            time.sleep(25)
def connect():
    health()
    env._GW=Gateway(D)
def call(tag,prompt,seed,system='Write a deterministic compact Python heuristic.',temp=.7,limit=2200,phase='inner',kind='heuristic'):
    health()
    p=D/'requests'/(tag+'.json')
    assert p.resolve().is_relative_to(D)
    params=dict(model=env.MODEL,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],
        seed=seed,user='fair-study-'+str(seed),temperature=temp,max_tokens=limit)
    with env.network_slot():
        obj=env.gateway().request(params,p,kind,phase+'/train')
    return (obj['choices'][0]['message'].get('content') or '').strip()
def prompt(text,f,prev=None):
    x=env.evaluation.TASKS[f]+'\n'+env.evaluation.CONTRACT+'\nUse the fixed skill below to write a feasible constructive heuristic. Return only compact Python code. No third-party packages or external state.\nFixed skill:\n'+text
    if prev is not None:
        feedback='Design scores vs reference (higher is better): '+str([round(v,1) for v in prev['design']])+'.'
        if prev['error']:feedback+=' Evaluator returned: '+prev['error']
        x+='\nPrior program:\n'+prev['source']+'\n'+feedback+'\nUse this feedback to make a substantive improvement consistent with the fixed skill.'
    return x
def one(text,f,tag,n,prev=None):
    src=env.strip_fence(call(tag,prompt(text,f,prev),n))
    health()
    a=env.scored(src,'design',f)
    return dict(source=src,design=a['scores'],error=next((v['error'] for v in a['raw'] if 'error' in v),''))
def key(t):return (-t['design'].count(-100),st.mean(t['design']))
def chain(job):
    a,f,s,stop=job
    name=f'{s}/{a}/{f}'
    dest=D/'pilot'/(name+'.json')
    z=read(dest) if dest.exists() else []
    for h in range(len(z)+1,stop+1):
        n=int(env.digest(['d14-inner-matched',s,f,h])[:7],16)
        t=one(skills[a],f,'pilot/'+name+'/'+str(h),n,z[-1] if z else None)
        z.append(t)
        j=max(range(len(z)),key=lambda i:key(z[i]))
        t['kept']=j+1
        t['selection']=env.scored(z[j]['source'] if any(v>-100 for v in z[j]['design']) else '','selection',f)['scores']
        save(dest,z)
        if h in (2,5,10,20):print(name,h,'best',j+1,'selection',round(st.mean(t['selection']),3),flush=True)
def main():
    connect()
    plan=dict(texts=skills,blocks=NUMS,families=list(F),depth=20,model=env.MODEL,panels=env.digest(env.CASES),
              protocol=hashlib.sha256((D/'plan.md').read_bytes()).hexdigest(),runner=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    lock(D/'inner-design.json',plan)
    jobs=[]
    for s in NUMS:
        group=[(a,f,s) for a in skills for f in F]
        random.Random(s).shuffle(group)
        jobs.extend(group)
    with ThreadPoolExecutor(4) as pool:
        for end in (2,5,10,20):
            for _ in pool.map(chain,[(*j,end) for j in jobs]): pass
            print('ALL COMPLETE THROUGH DRAFT',end,flush=True)
    lock(D/'inner-done.json',dict(trajectories=len(jobs),depth=20))
if __name__=='__main__':
    with (D/'pilot.lock').open('a') as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
