"""Skill-level adaptations, controlled last-round experiment. No third-party LACE code required."""
import os,sys,shutil,json,fcntl,time,itertools
from pathlib import Path
from unittest.mock import patch
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
OUT=Path(__file__).resolve().parent
sys.path[:0]=[str(OUT.parent/'mini-set-v1'),str(OUT.parent)]
import train as base
from train import env,mechanism,prior,alg,ROOT,SEEDS,FAMILIES,sample,sha,read,write,digest,lock_json
import numpy as np
NAME=OUT.name
OPS=('LR','RR','CC','SYN','DI')
GOAL=dict(
 LR='Change one decision in A to help with its likely weak cases. Name which decision in reason. Leave the rest intact.',
 RR='Diagnose a structural weakness in A. Replace the central reasoning with a substantially different algorithmic construction, retaining sound pieces. The weaker A is, the more radical the change can be.',
 CC='Build one conditional decision from A and B. Hypothesize when each rule has an advantage. Give a cheap, observable test that selects the A-style action on one regime and the B-style action otherwise. Give both exact rules, no random mixing, arithmetic averaging or referring to A or B by name.',
 SYN='Explain the difference between stronger A and weaker B in reason. Infer a structural cause of their differences, including when B might win. Design a new decision informed by this comparison. It need not copy or switch between the parents.',
 DI='Identify what all three have in common in reason. Break those shared assumptions with a different algorithmic construction. Cover situations the others miss, even at the cost of performance on cases they already handle well.')
def disk():
    if shutil.disk_usage(ROOT).free<=40.12*2**30 or (OUT/'STOP').exists():raise SystemExit('paused by disk or stop guard')
def health():
    while True:
        disk()
        g=sample()
        write(OUT/'health.json',g)
        if g['free_GiB']<=40.12:raise SystemExit('Storage')
        if g['idle']>=20 and g['mem_pct']>=17:return
        time.sleep(20)
def ranks(a):
    # scores are [members,cases], higher is better, tied members share midrank
    diff=a[:,None,:]-a[None,:,:]
    return 1+(diff>1e-9).sum(0)+.5*((np.abs(diff)<=1e-9).sum(0)-1)
def inputs(s,op):
    old,m=base.start(s)
    scores=prior.data(old)[:,:,:84].mean(1)
    r=ranks(scores)
    assert np.allclose(r.sum(0),6)
    av=r.mean(1)
    rng=np.random.default_rng(int(digest([NAME,'parents',s,op])[:13],16))
    def draw(w):
        if not w.sum():w=np.ones(len(w))
        return int(rng.choice(len(w),p=w/w.sum()))
    if op=='LR':ids=[draw(1/av)]
    if op=='RR':ids=[draw(av)]
    if op=='CC':
        pairs=list(itertools.combinations(range(3),2))
        ids=list(pairs[draw(np.array([np.abs(r[a]-r[b]).mean() for a,b in pairs]))])
    if op=='SYN':
        first=draw(1/av)
        v=av.copy();v[first]=0
        ids=sorted([first,draw(v)],key=av.__getitem__)
    if op=='DI':ids=[0,1,2]
    msg=['Interfaces provided separately:\n'+'\n'.join(env.evaluation.TASKS.values()),env.evaluation.CONTRACT,GOAL[op],
        'Use A as the edit base. A whole-range replacement is allowed. The result must stand alone for a new agent who will see only one interface.']
    stat=dict(ids=[old[i]['id'] for i in ids],ranks=[float(av[i]) for i in ids])
    if op in ['LR','RR','SYN']:
        msg.append('Mean design rank out of 3 (1 best, ties share rank): '+', '.join(f'{c} = {av[i]:.3f}' for c,i in zip('ABC',ids)))
    if len(ids)==2:
        i,j=ids
        w=int((r[i]<r[j]).sum());l=int((r[j]<r[i]).sum());t=84-w-l
        stat['wins']=[w,l,t]
        msg.append(f'84 design cases: A wins {w}, B wins {l}, ties {t}.')
    for k,i in enumerate(ids[1:]):msg.append(chr(66+k)+' for comparison:\n'+old[i]['skill'])
    parent=old[ids[0]]['skill']
    msg.append('A to edit:\n'+'\n'.join(f'{j} | {line}' for j,line in enumerate(parent.splitlines(),1)))
    msg.append('Return your reason and changes as JSON.')
    return parent,'\n\n'.join(msg),stat
def model(tag,*args,**kw):
    disk()
    n,s,op,suffix=tag.split('/',3)
    assert n==NAME and int(s) in SEEDS and op in OPS and 'seed' not in kw
    original=f'fair-confirm-skill/{s}/s18/{suffix}'
    old=read(ROOT/'calls'/(original+'.json'))['request']
    seed=int(env.digest(original)[:7],16)
    assert old['seed']==seed and old['model']==env.MODEL
    for key,d in [('temperature',.7),('max_tokens',2200)]:assert old[key]==kw.get(key,d)
    return base.raw(tag,*args,seed=seed,**kw)
def order():
    return [(s,OPS[(i+n)%5]) for n in range(5) for i,s in enumerate(SEEDS)]
def lock():
    files=['instances.json','mechanism.py','forward_skill.py','fair_shared.py','paired_train.py','stable_choice.py','assess.py','mini-set-v1/train.py','mini-set-v1/metrics.py',NAME+'/plan.md',NAME+'/operators.py']
    plan=dict(code={f:sha(ROOT/f) for f in files},states={s:sha(base.R/f'seed-{s}/set/state.json') for s in SEEDS},
              trials=[(s,op,digest(inputs(s,op))) for s,op in order()],model=env.MODEL)
    lock_json(OUT/'plan.json',plan)
def candidate(s,op):
    fn=OUT/'trials'/f'{s}-{op}.json'
    if fn.exists():return read(fn)
    parent,prompt,stat=inputs(s,op)
    tag=f'{NAME}/{s}/{op}'
    health()
    with patch.object(env,'llm',model):
        raw=env.llm(tag+'/propose',prompt,system=mechanism.SYSTEM,temperature=.45,max_tokens=950)
        skill=mechanism.parse(raw,parent)
        tags=[tag+'/a',tag+'/b']
        rows=[]
        for key in tags:
            health()
            rows.append(env.evaluate(key,skill))
    c=alg.member(env,rows,tags,op,skill,op,stat['ids'])
    c.update(selection_note=stat,changed=skill!=parent)
    lock_json(fn,c)
    return c
def main():
    disk()
    lock()
    assert len(set(order()))==30
    if sys.argv[1]=='check':
        for s in SEEDS:print(s,[(op,inputs(s,op)[2]['ids']) for op in OPS])
        return
    assert sys.argv[1]=='train'
    with (OUT/'train.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_NB|fcntl.LOCK_EX)
        for i,(s,op) in enumerate(order(),1):
            c=candidate(s,op)
            old,m=base.start(s)
            print(i,s,op,'edited',c['changed'],'single-swap selection',[x['id'] for x in prior.choose(old+m[-3:-1]+[c])],flush=True)
if __name__=='__main__':main()
