"""Additional matched checks. No model calls unless explicitly launched in worker mode."""
from pathlib import Path
import os,sys,time,subprocess,random,shutil,statistics,json
from collections import Counter
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import trial as main
import tasks,scoring
from trial import c,env,read,lock,write,st,metrics_abc as met,HERE
import readout
import numpy as np

def root(task,s):
    assert (task=='rules'and s in c.SEEDS)or(task=='flow' and s in main.CONF)
    return HERE/task/str(s)
def block(task,s):
    if task=='rules':
        bundle=read(c.base(s)/'locked'/'b36.json')['docs']
        return {name:bundle[name]for name in ('start','set','opt')}
    v=read(main.home(s)/'frozen.json')
    return {k:v['docs'][k] for k in main.plan(s)}
def prepare(task,s):
    register=main.verify()
    docs=block(task,s)
    assert len(docs)==(3 if task=='rules'else 4)
    sig={'seed':s,'variant':task,'main':env.digest(register),'docs':env.digest(docs),
         'inputs':{name:c.sha(HERE/name) for name in ('probe.py','tasks.py','taillard.csv','diagnostics-plan.md')}}
    if task=='rules':
        refs,items=readout.names(s,docs)
        sig['panel']=env.digest(c.panel())
        assert all(read(c.base(s)/'test'/'b36.json')['refs'][k]==r for k,r in refs.items())
    else:
        refs,items=main.draw_keys(s,docs)
        refs={name:[[v.replace('impl/follow_readout/','impl/flow/')for v in g]for g in grid]for name,grid in refs.items()}
        items={k.replace('impl/follow_readout/','impl/flow/'):v for k,v in items.items()}
        sig['panel']=env.digest(flowsets())
    return sig,refs,items
class Gateway(c.cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir).parts
        assert rel[:2]==('requests','impl') and rel[2]in ('abc_readout','flow') and rel[3]==self.run_dir.name
        return super().request(payload,path,kind,'supplementary-'+self.run_dir.parent.name+'-'+rel[3]+'/readout')

def setup(task,s,folder):
    def local_guard():
        if (folder.parent/'STOP').exists():raise RuntimeError('Paused supplementary study')
        main.guard()
    c.inner.D=c.x.D=folder
    c.inner.health=c.x.health=local_guard
    local_guard()
    if task=='rules':env.evaluation.TASKS=main.interface(True)
    env._GW=Gateway(folder)

def fjob(ps,id):
    return dict(id=id,times=ps,reference=tasks.makespan(ps,tasks.neh(ps)))
def flowsets():
    cmp=tasks.official()
    reserved={int(row['seed'])for row in __import__('csv').DictReader((HERE/'taillard.csv').read_text().splitlines())}
    panels={}
    for sp,n in [('design',28),('selection',12)]:
        out=[]
        for i in range(n):
            seed=1+int(env.digest(['skill-s-20261216-flow',sp,i])[:10],16)%2147483646
            assert seed not in reserved
            reserved.add(seed)
            table=tasks.taillard(20,(5,10,20)[i%3],seed)
            out.append(fjob(table,f'{sp}-{i+1}'))
        panels[sp]=out
    panels['test']=[fjob(a,k)for k,a in cmp.items()]
    assert len({env.digest(v['times'])for group in panels.values()for v in group})==70
    return panels
HARNESS="""
import sys,json
source,instances=json.loads(sys.argv[1])
rows=[]
for instance in instances:
    try:
        vocabulary={"__name__":"candidate"}
        exec(compile(source,"<order_jobs>","exec"),vocabulary)
        answer=vocabulary["order_jobs"](tuple(tuple(r)for r in instance))
        if not isinstance(answer,(list,tuple)) or len(answer)!=len(instance) or any(type(v)!=int for v in answer): raise ValueError("expected one job ID per input job")
        rows.append({"actions":list(answer)})
    except Exception as exc:
        rows.append({"error":type(exc).__name__+": "+str(exc)[:170]})
print(json.dumps({"rows":rows}))
"""
# Preserve the existing WASI memory/time limits and global CPU lock.
# The worker receives processing times only, never the reference objective or case identifier.
_host=SimpleNamespace(replay_cost=tasks.makespan)
wasm=st._bind(env.execute,HARNESS=HARNESS,evaluation=_host)
def score_flow(folder,src,rows):
    path=folder.parent/'cache'/(env.digest([src,rows,'taillard-probe-1'])+'.json')
    if path.exists():return read(path)
    out=[]
    for i in range(0,len(rows),4):
        main.guard()
        group=rows[i:i+4]
        raw=wasm(src,[a['times']for a in group]) if src.strip() else [dict(error='no program')for _ in group]
        for r,z in zip(group,raw,strict=True):
            value=100*(r['reference']/z['cost']-1)if 'cost'in z else -100.
            out.append(dict(id=r['id'],score=value,**z))
    write(path,out)
    return out

TASK="""Write order_jobs(times) -> list[int] for a permutation flow shop. All jobs are initially available. All jobs visit machines in order 0,1,...,m-1. Each machine processes one job at a time, without preemption, in the same job order on every machine. A job waits for its prior machine and the prior job on that machine. Minimize the finish time of the last job on the last machine (makespan).
times is an immutable tuple of n job rows containing m positive integer durations. times[j][k] is the duration of job j on machine k. Return one permutation of all integers from 0 through n-1. All times are visible, with no future arrivals. The evaluator computes makespan. Design a bounded constructive heuristic. It must be cheap enough to process many cases. Use deterministic Python 3.10 or later, standard library only. Return only compact Python code, without external state.
Fixed skill:
"""
def generate_flow(s,tag,j,text,panels):
    base=root('flow',s)
    path=base/(tag+'.json')
    if path.exists():
        r=read(path);assert r['tag']==tag and r['skill']==text
        return r
    trials=[]
    for n in (1,2):
        msg=TASK+text
        if n==2:
            prev=trials[0]
            msg+=('\nPrior program:\n'+prev['source']+'\nDesign scores vs reference (higher is better): '+
                  str([round(x,1)for x in prev['design']])+'.'+(' Evaluator returned: '+prev['error']if prev['error']else'')+
                  '\nUse this feedback to make a substantive improvement consistent with the fixed skill.')
        code=env.strip_fence(c.inner.call(f'{tag}/inner/flow/{n}',msg,c.x.evalseed(s,'flow',j,'flow',n)))
        z=score_flow(base,code,panels['design'])
        trials.append(dict(source=code,design=[r['score']for r in z],error=next((r['error']for r in z if 'error'in r),''),iteration=n))
    keep=max(trials,key=c.inner.key)
    src=keep['source'] if max(keep['design'])>-100 else ''
    val=score_flow(base,src,panels['selection'])
    r=dict(skill=text,tag=tag,trials=trials,selected=keep['iteration'],sources={'flow':src},selection=[z['score']for z in val])
    write(path,r)
    return r

def run(task,s):
    sig,refs,items=prepare(task,s)
    base=root(task,s);base.mkdir(exist_ok=True,parents=True)
    with c._lock_file(base/'run.lock'):
        lock(base/'design.json',sig)
        if (base/'done.json').exists():return
        setup(task,s,base)
        hold=c.panel() if task=='rules'else flowsets()
        keys=sorted(items)
        random.Random(s+531).shuffle(keys)
        def draw(k):
            j,doc=items[k]
            result=c.BASEIMPL(s,'abc_readout',j,doc)if task=='rules'else generate_flow(s,k,j,doc,hold)
            assert result['tag']==k
        with ThreadPoolExecutor(2 if task=='rules'else 3)as pool:
            for i,_ in enumerate(pool.map(draw,keys)):
                if i%8==0:print(task,s,'implemented',i+1,len(keys),flush=True)
        for i,k in enumerate(keys):
            main.guard()
            dest=base/'cases'/(env.digest(k)+'.json')
            if dest.exists():continue
            rec=read(base/(k+'.json'))
            if task=='rules':scores,err=c.assess.score_draw(rec['sources'],hold,env,output=base.parent)
            else:
                rows=score_flow(base,rec['sources']['flow'],hold['test'])
                scores=[r['score']for r in rows]
                err=[r for r in rows if 'error'in r]
            assert len(scores)==(120 if task=='rules'else 30)and sum(z==-100 for z in scores)==len(err)
            write(dest,dict(tag=k,stamp=env.digest(rec),selection=rec['selection'],scores=scores,errors=err))
        lock(base/'done.json',dict(seed=s,refs=refs,sig=env.digest(sig)))
        print('done',task,s,len(keys),flush=True)

def test_worker():
    # Deliberately invalid permutations verify the trusted replay check.
    rows=list(tasks.official().values())[:3]
    for src,method in [('def order_jobs(times): return list(range(len(times)))',True),
                       ('def order_jobs(times): return [0]*len(times)',False),
                       ('def order_jobs(times): return [True]*len(times)',False)]:
        c.inner.D=HERE
        main.guard()
        got=wasm(src,rows)
        assert len(got)==3
        if method:assert all(r['cost']==tasks.makespan(case,list(range(len(case))))for r,case in zip(got,rows))
        else:assert all('error'in r for r in got)
    print('WASI identity and two rejection tests passed.')
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='check':
        tasks.checks();print('schedule panel',env.digest(flowsets()))
        for s in c.SEEDS:prepare('rules',s)
        print('Verified matched skill exports.')
    elif sys.argv[1]=='workercheck':test_worker()
    elif sys.argv[1]=='worker':run(sys.argv[2],int(sys.argv[3]))
    else:
        task=sys.argv[1];assert task in ('rules','flow')
        ids=list(map(int,sys.argv[2:]))
        assert ids and len(set(ids))==len(ids)
        os.nice(12)
        def work(s):
            path=root(task,s)
            path.mkdir(exist_ok=True,parents=True)
            with (path/'run.log').open('a',buffering=1)as f:
                v=subprocess.run([sys.executable,'-Bu',str(HERE/'probe.py'),'worker',task,str(s)],cwd=HERE,stdout=f,stderr=subprocess.STDOUT)
            print(task,s,v.returncode,flush=True)
            return v.returncode
        with ThreadPoolExecutor(3)as pool:failed=list(pool.map(work,ids))
        raise SystemExit(int(any(failed)))

