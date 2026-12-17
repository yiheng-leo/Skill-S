"""Fresh evaluation of immutable skill texts, with the original WASI program runner."""
from core import base,env,read,lock,write,HERE,OLD
import core as c, selection
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import math, random, time

def names(s,docs):
    tasks={}
    assignments={}
    for k,group in docs.items():
        occ=Counter()
        references=[]
        for text in group:
            salt=occ[text]; occ[text]+=1
            runs=[]
            for rep in range(3):
                j=3*salt+rep
                key=f'impl/abc_readout/{s}/{j:03d}/'+env.digest(text)[:24]
                runs.append(key)
                if key in tasks:assert tasks[key]==(j,text)
                tasks[key]=(j,text)
            references.append(runs)
        assignments[k]=references
        assert len({key for src in references for key in src})==9
    return assignments,tasks

def score(s,t,hold):
    c.guard()
    file=base(s)/'scored'/t.replace('/','_')
    dest=file.with_suffix('.json')
    record=read(c.cached(s,t))
    assert record['tag']==t and t.endswith(env.digest(record['skill'])[:24])
    stamp=dict(tag=t,hash=env.digest(record),panel=env.digest(hold))
    if dest.exists():
        data=read(dest)
        assert all(data[k]==v for k,v in stamp.items())
        return data
    scores,err=c.assess.score_draw(record['sources'],hold,env,output=HERE/'confirmation')
    assert len(scores)==120 and all(math.isfinite(x) for x in scores)
    data=dict(**stamp,scores=scores,errors=err,selection=record['selection'],
              invalid=sum(v==-100 for v in scores))
    write(dest,data)
    return data

def run(s,b):
    with c._lock_file(HERE/'manifest.lock'):
        lock(HERE/'readout.lock.json',{n:c.sha(HERE/n)for n in ['readout.py','selection.py','readout-plan.md']})
    plan=selection.release(s,b)
    dest=base(s)/'test'/f'b{b}.json'
    if dest.exists():
        check=read(dest)
        assert check['frozen']==env.digest(plan)
        return
    ids,tasks=names(s,plan['docs'])
    items=list(tasks)
    random.Random(1957+b+s).shuffle(items)
    print('frozen',s,b,len(items),'distinct new implementations before reuse',flush=True)
    def impl(t):
        j,text=tasks[t]
        assert c.implementation(s,'abc_readout',j,text)['tag']==t
    with ThreadPoolExecutor(2) as pool:
        for j,_ in enumerate(pool.map(impl,items)):
            if j%10==0:print('implementations',s,b,j+1,len(items),flush=True)
    hold=c.panel()
    assert env.digest(hold)==read(HERE/'design.json')['panels'][c.PANELS[0]]
    for j,key in enumerate(items):
        score(s,key,hold)
        if j%15==0:print('fresh panel replay',s,b,j+1,len(items),flush=True)
    write(dest,dict(frozen=env.digest(plan),panel=env.digest(hold),refs=ids))
    print('fresh endpoint complete',s,b,time.strftime('%H:%M:%S'),flush=True)

def retrieve(s,b):
    plan=read(base(s)/'locked'/f'b{b}.json')
    info=read(base(s)/'test'/f'b{b}.json')
    assert info['frozen']==env.digest(plan) and info['panel']==env.digest(c.panel())
    refs,tasks=names(s,plan['docs'])
    assert refs==info['refs']
    rows={}
    for t in tasks:
        rec=read((base(s)/'scored'/t.replace('/','_')).with_suffix('.json'))
        assert rec['tag']==t and rec['panel']==info['panel'] and rec['hash']==env.digest(read(c.cached(s,t)))
        rows[t]=rec
    return plan,refs,rows

