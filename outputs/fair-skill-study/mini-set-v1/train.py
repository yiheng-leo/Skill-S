"""Paired last-CS experiment, isolated run. 'train' is the only live mode."""
from pathlib import Path
import os
for var in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):os.environ[var]='1'
OUT=Path(__file__).resolve().parent
import sys,time,fcntl,hashlib,json,shutil
sys.path.insert(0,str(OUT.parent))
from assess import ROOT,FAMILIES,read,write,digest
from replicate_hybrid import lock_json
import mechanism,forward_skill as prior,paired_train as alg, fair_shared as env
from resource_guard import sample
from unittest.mock import patch
R=ROOT/'confirm-study'
SEEDS=(701,702,703,801,802,803)
NAME='mini-set-v1'
APPEND="""
One additional requirement for this CS edit: isolate ONE decision with a concrete trigger computed from the visible inputs. Only the triggered case should take the alternative action. Specify the existing behavior for all other cases explicitly. Keep the original action legality, priority direction, initial and terminal costs, updates of position, pending work, and resource accounting. In a simulation each iteration must make progress. Do not rewrite unrelated steps. Before answering, mentally trace one active and one inactive example. Output only the original requested JSON.
"""
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def lock():
    hashes={f:sha(ROOT/f) for f in ('mini-set-v1/train.py','mini-set-v1/plan.md','mechanism.py','paired_train.py','forward_skill.py','fair_shared.py','instances.json','neutral-study/common.json','assess.py','stable_choice.py')}
    data=dict(sha=hashes,seeds=SEEDS,states={str(s):sha(R/f'seed-{s}/set/state.json') for s in SEEDS})
    lock_json(OUT/'training-plan.json',data)
    return data
def state(seed):
    return read(R/f'seed-{seed}/set/state.json')
def group(members,ids):return [next(m for m in members if m['id']==i) for i in ids]
def start(seed):
    st=state(seed);m=st['members']
    old=group(m,st['rounds'][-2]['retained'])
    assert len(m)==18 and [v['id'] for v in prior.choose(old+m[-3:])]==st['rounds'][-1]['retained']
    assert m[-1]['operator']=='CS'
    return old,m
def disk():
    if shutil.disk_usage(ROOT).free<40.12*(2**30):raise SystemExit('Free space guard')
    if (OUT/'STOP').exists():raise SystemExit('Pilot paused')
def health():
    disk()
    while True:
        g=sample()
        write(OUT/'health.json',g)
        if g['free_GiB']<=40.12:raise SystemExit('Free space limit')
        if g['idle']>=20 and g['mem_pct']>=17:return
        print('Waiting for recovery',g,flush=True)
        time.sleep(22);disk()
raw=env.llm
def model(tag,prompt,system='Return only the requested response.',**kwargs):
    disk()
    p=tag.split('/');assert p[0]==NAME and 'seed' not in kwargs
    if p[2]=='s18':
        old=tag.replace(NAME+'/','fair-confirm-skill/',1)
        rec=read(ROOT/'calls'/(old+'.json'))['request']
        seed=int(env.digest(old)[:7],16)
        assert rec['seed']==seed and rec['model']==env.MODEL and all(rec[k]==v for k,v in kwargs.items())
        if p[-1]=='propose':
            assert rec['messages']==[dict(role='system',content=system),dict(role='user',content=prompt)]
            prompt+=APPEND
        else:assert p[4]=='inner' and p[3] in ('a','b')
    else:
        assert len(p)==8 and p[5]=='inner' and p[2] in ('0','1','2')
        seed=int(env.digest(['fair-confirm-readout',*p[1:4],*p[-2:]])[:7],16)
    return raw(tag,prompt,system=system,seed=seed,**kwargs)
def one(s):
    old,m=start(s)
    tag=f'{NAME}/{s}/s18'
    path=OUT/f'proposal-{s}.json'
    if path.exists():return read(path)
    health()
    with patch.object(env,'llm',model):
        op,ps,text=mechanism.author(env,tag,5,2,old)
        assert op=='CS' and ps==m[-1]['parents']
        labels=[tag+'/a',tag+'/b']
        rows=[]
        for q in labels:
            disk()
            rows.append(env.evaluate(q,text))
    c=alg.member(env,rows,labels,'s18g',text,op,ps)
    lock_json(path,c)
    return c
def run():
    lock()
    with (OUT/'train.lock').open('a') as fh:
        fcntl.flock(fh,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for s in SEEDS:
            c=one(s)
            old,m=start(s)
            print(s,'new text',c['skill'] not in [x['skill'] for x in m[:-1]],'retained',[x['id'] for x in prior.choose(old+m[-3:-1]+[c])],flush=True)
if __name__=='__main__':
    if sys.argv[1]=='train':run()
    elif sys.argv[1]=='check':
        for s in SEEDS:
            old,m=start(s)
            class Inspect:
                CASES=env.CASES
                evaluation=env.evaluation
                @staticmethod
                def llm(tag,prompt,system,**kw):
                    req=read(ROOT/'calls'/('fair-confirm-skill/'+str(s)+'/s18/propose.json'))['request']
                    assert req['messages']==[dict(role='system',content=system),dict(role='user',content=prompt)]
                    assert req['seed']==int(env.digest(f'fair-confirm-skill/{s}/s18/propose')[:7],16)
                    return '{}'
            print(s,mechanism.author(Inspect,f'{NAME}/{s}/s18',5,2,old)[0],len(old))
        print(sample())
