"""Common-start budget and initialization screen. Uses a fresh draw and case namespace."""
from inner import *
from backend import _lock_file
import assess, et_runner, opt_runner, set_train, itertools, math, re
from collections import Counter,defaultdict
from statistics import fmean as avg
from concurrent.futures import as_completed
from contextlib import contextmanager
from assess import write
SEEDS=(91501,91502,91503)
ARMS=('set','opt','evo','trace')
Q=D/'outer'
FOLDER=Q/'frozen'
def stamp():
    return dict(version='dec14-matched-v1',seeds=list(SEEDS),model=env.MODEL,training=env.digest(env.CASES),
        files={nm:hashlib.sha256((D/nm).read_bytes()).hexdigest() for nm in
        ('set_train.py','opt_runner.py','et_runner.py','inner.py','outer-plan.md')})
def panel(seed):
    return assess.make_panel(env.benchmarks,panel_key=f'skill-s-20261214-diagnostic-v1-{seed}')
def freeze():
    Q.mkdir(exist_ok=True);FOLDER.mkdir(exist_ok=True)
    lock(Q/'manifest.json',dict(stamp(),panels={str(s):env.digest(panel(s)) for s in SEEDS},starting=skills))
def evalseed(s,role,j,f,n):return int(env.digest(['dec14-match-v1',s,role,j,f,n])[:7],16)
def ordinal(tag,arm,slot,nchains):
    tail=tag.split('/')[-1]
    if arm=='set':
        return int(tag.split('/')[2])*2+('ab'.index(tail))
    if tail=='initial':i=0
    elif tail.startswith('eval'):i=int(tail[4:])
    elif tail.startswith('fast-'):
        a=int(tail[5:]);i=a+max(0,(a-1)//2-1)
    elif tail.startswith('slow-'):i=3*int(tail[5:])-1
    else: raise ValueError('Unexpected evaluation tag '+tag)
    return i*nchains+slot
def implementation(seed,role,j,text):
    health()
    name=f'impl/{role}/{seed}/{j:03d}/'+env.digest(text)[:24]
    path=D/(name+'.json')
    with _lock_file(D/'.call-locks'/env.digest(name)):
        if path.exists():
            r=read(path)
            assert r['skill']==text and r['tag']==name
            return r
        def family(f):
            drafts=[]
            for n in (1,2):
                task=f'{name}/inner/{f}/{n}'
                t=one(text,f,task,evalseed(seed,role,j,f,n),drafts[-1] if drafts else None)
                t['iteration']=n
                drafts.append(t)
            win=max(drafts,key=key)
            src=win['source'] if any(v>-100 for v in win['design']) else ''
            v=env.scored(src,'selection',f)['scores']
            return f,dict(source=src,trials=drafts,design=win['design'],selection=v,selected=win['iteration'])
        with ThreadPoolExecutor(3) as pool: by=dict(pool.map(family,F))
        r=dict(skill=text,tag=name,mode='sequential',sources={f:by[f]['source'] for f in F},
               trials={f:by[f]['trials'] for f in F},selected={f:by[f]['selected'] for f in F})
        for sp in ['design','selection']:
            r[sp]=[by[f][sp][i] for i in range(env.COUNTS[sp]) for f in F]
        write(path,r)
        return r
class Env:
    MODEL=env.MODEL
    FAMILIES=F
    CASES=env.CASES
    evaluation=env.evaluation
    def __init__(self,arm,s,init,b,chains,slot):
        self.arm,self.s,self.slot,self.nc,self.b=arm,s,slot,chains,b
        self.run_id='d14-'+init+'-'+arm+'-'+str(chains)+('-'+str(b) if arm!='set' else '')
        self.run_key=self.run_id+'-matched-v1'
        self.key=f'ops/{self.run_id}/{s}/{slot}'
    def llm(self,tag,prompt,system='Return only the requested response.',temperature=.7,max_tokens=2200):
        path=self.key+'/'+tag
        num=int(env.digest(path)[:7],16)
        return call(path,prompt,num,system,temperature,max_tokens,phase='operator-'+self.arm,kind='operator')
    def evaluate(self,tag,skill,mode='sequential'):
        assert mode=='sequential'
        j=ordinal(tag,self.arm,self.slot,self.nc)
        if not 0<=j<self.b:raise ValueError(('slot',tag,j,self.b))
        r=implementation(self.s,'train',j,skill)
        write(D/self.key/'usage'/f'{j:03d}.json',dict(tag=tag,target=r['tag'],charged=j))
        return dict(r,tag=tag,cache_tag=r['tag'])
def path(s,label,arm):return FOLDER/f'{s}-{label}-{arm}.json'
def training(job):
    s,init,b,chains,arm=job
    label=f'{init}-{b}-{chains}'
    result=path(s,label,arm)
    if result.exists():return
    text=skills[init]
    folder=Q/'runs'/str(s)/init/arm
    base=folder/f'b{b}-k{chains}'
    if arm=='set':
        h=Env(arm,s,init,b,chains,0)
        docs=set_train.run(h,s,text,folder,b)
        if b==72:lock(path(s,f'{init}-36-3',arm),read(folder/'g5.json')['texts'])
    else:
        docs=[]
        for i in range(chains):
            h=Env(arm,s,init,b,chains,i)
            dest=base/str(i)
            if arm=='opt':doc=opt_runner.run(h,s,i,text,dest,b//(chains*3))['skill']
            else:doc=et_runner.run(h,arm,s,i,text,dest,b//chains)
            assert isinstance(doc,str) and doc.strip()
            docs.append(doc)
            print('chain',job,i,'completed',flush=True)
        if chains==1:docs=docs*3
    assert len(docs)==3
    lock(result,docs)
    print('trained',s,label,arm,len(set(docs)),flush=True)
def readout(s,label,arm):
    target=Q/'scores'/f'{s}-{label}-{arm}.json'
    text=read(path(s,label,arm))
    if target.exists():
        assert read(target)['hash']==env.digest(text)
        return
    hold=panel(s)
    assert env.digest(hold)==read(Q/'manifest.json')['panels'][str(s)]
    rows=[]
    for i,doc in enumerate(text):
        for k in range(3):
            r=implementation(s,'readout',i*3+k,doc)
            health()
            scores,errors=assess.score_draw(r['sources'],hold,env,output=Q)
            assert len(scores)==120
            rows.append(dict(tag=r['tag'],errors=errors,scores=scores,selection=r['selection']))
    write(target,dict(hash=env.digest(text),rows=rows))
    print('readout',s,label,arm,flush=True)
CASES=[('simple',36,3,ARMS),('simple',36,1,ARMS[1:]),('simple',72,3,ARMS),
       ('minimal',36,3,ARMS[:2]),('A-strict',36,3,ARMS[:2])]
def batch(idx):
    init,b,k,arms=CASES[idx];label=f'{init}-{b}-{k}'
    jobs=[(s,init,b,k,a) for s in SEEDS for a in arms]
    random.Random(103+idx).shuffle(jobs)
    # One native chain at a time. Keep two other algorithms in flight.
    def worker(tasks):
        for task in tasks:training(task)
    q=[t for t in jobs if t[-1]=='opt']
    v=[t for t in jobs if t[-1]!='opt']
    with ThreadPoolExecutor(3) as pool:
        todo=[pool.submit(worker,j) for j in [q,v[::2],v[1::2]]]
        for fut in as_completed(todo):fut.result()
    for s in SEEDS:
        lock(path(s,init,'unchanged'),[skills[init]]*3)
    jobs=[(s,label,a)for s in SEEDS for a in arms]+[(s,init,'unchanged')for s in SEEDS]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda j:readout(*j),jobs))
    lock(Q/('finished-'+label+'.json'),dict(arms=list(arms),seeds=list(SEEDS)))
    print('COMPLETED',label,flush=True)
def verify():
    opt_runner.pinned.check_inputs()
    for k in [1,3]:
        for e in [4,8,12,24]:
            tags=['initial']
            for j in range(1,e*2+1):
                tags.append('fast-'+str(j))
                if j>=4 and j%2==0:tags.append('slow-'+str(j//2))
            assert sorted(ordinal(tag,'opt',i,k) for i in range(k) for tag in tags)==list(range(3*e*k))
    for s in SEEDS:
        cases=panel(s)
        alt=[*env.CASES['design'],*env.CASES['selection'],*cases,*read(ROOT/'lace-rounds-v1/instances.json')['cases']]
        ids=[env.digest({k:v for k,v in case.items() if k not in ('id','group','size','seed')}) for case in alt]
        assert len(ids)==len(set(ids))
    print('Pilot imports, case separation and budget arithmetic verified.',flush=True)
if __name__=='__main__':
    verify()
    if 'check' in sys.argv:sys.exit()
    with (D/'outer.lock').open('a') as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        connect();freeze()
        for i in (list(map(int,sys.argv[1:])) or list(range(len(CASES)))):
            batch(i)
