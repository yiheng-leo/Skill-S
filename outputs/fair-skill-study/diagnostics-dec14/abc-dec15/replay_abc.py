"""Non-feedback check, with cached *code* on a second panel, never calls an LLM.
Only rescoring the retained policy. Selection splits are not regenerated.
"""
import os,time,sys
from pathlib import Path
from collections import defaultdict
from functools import lru_cache
import core as c
from core import env,base,read,write,HERE
import candidates as gen,selection
import numpy as np
from ledger import Book,OPTS
OUT=HERE/'progress-cache'
def jobs():
    for s in c.SEEDS:
        for k in OPTS:
            caps=[b for b in c.BUDGETS if (base(s)/'exports'/f'{k}-{b}.json').is_file()
                  or s in c.OLD_SEEDS and k in ('opt','set') and b<=72]
            if not caps:continue
            for b in (caps if k=='opt' else [max(caps)]):
                yield s,k,b
def path(s,tag):
    return OUT/'lookup'/str(s)/(tag.replace('/','_')+'.json')
@lru_cache(1)
def panel():
    hold=c.panel(1)
    assert env.digest(hold)==read(HERE/'design.json')['panels'][c.PANELS[1]]
    assert [it['family']for it in hold]==[f for f in c.inner.F for _ in range(40)]
    return hold
def stamp(record):
    return dict(tag=record['tag'],panel=env.digest(panel()),sources=env.digest(record['sources']))
def lookup(s,tag,score=False):
    dest=path(s,tag)
    record=read(c.cached(s,tag))
    signature=stamp(record)
    if dest.exists():
        z=read(dest)
        assert all(z[k]==v for k,v in signature.items())
    elif score:
        c.guard()
        scores,err=c.assess.score_draw(record['sources'],panel(),env,output=OUT)
        assert len(scores)==120 and np.isfinite(scores).all()
        z=dict(**signature,scores=scores,errors=err)
        write(dest,z)
    else:return None
    assert z['tag']==tag
    return z
def rescore():
    os.nice(12)
    oldexec=env.execute
    def locked(source,cases):
        c.guard()
        return oldexec(source,cases)
    def forbidden(*args,**kwargs):raise RuntimeError('This check forbids all model access')
    env.execute=locked
    env.gateway=forbidden
    OUT.mkdir(exist_ok=True)
    c.inner.D=OUT
    c.verify()
    c.guard()
    book=Book()
    items={}
    for s,k,b in jobs():
        for row in book.stream(s,k,b):
            for t in row['retained']:
                for tag in t:items[(s,tag)]=None
    todo=[(s,t)for s,t in items if not path(s,t).is_file()]
    print(time.strftime('%T'),len(todo),'new replays of',len(items),'unique retained draws',flush=True)
    with c._lock_file(OUT/'replay.lock'):
        for i,(s,t) in enumerate(todo):
            z=lookup(s,t,score=True)
            if i%25==0 or i==len(todo)-1:print(time.strftime('%T'),i+1,'/',len(todo),flush=True)
    for s,t in items:assert lookup(s,t)
    print('Verified',len(items),'held-out replays at',time.strftime('%T'),flush=True)
if __name__=='__main__':rescore()
