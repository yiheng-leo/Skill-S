"""Machine scheduling and the H20 cumulative usage guard. The signed evaluator is unchanged."""
import os,time,json,threading,contextlib,fcntl,random
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def allowance(h):
    if h['paused']:return 0
    if min(h['idle']-31,h['mem_pct']-23,11-h['load1'],h['free_GiB']-43)<0:return 2
    if min(h['idle']-36,h['mem_pct']-25,10-h['load1'])<0:return 3
    if min(h['idle']-42,h['mem_pct']-27,9-h['load1'])<0:return 4
    return 5
active=set()
mu=threading.Lock()
@contextlib.contextmanager
def reserve(i):
    # Assign the smallest idle local worker. A chain needs no more than two at a time.
    with mu:
        local=next(k for k in range(5)if k not in active)
        active.add(local)
    try:yield local
    finally:
        with mu:active.remove(local)
def apply():
    import inner20 as a
    if getattr(a,'_resources17',False):return
    from h20_allowance import H20Gate,validate
    stamp=a.read(ROOT/'h20-operations.json')
    assert all(a.sha(ROOT/name)==sha for name,sha in stamp['files'].items())
    validate()
    a.Gate=H20Gate
    base=a.lane
    @contextlib.contextmanager
    def bounded(kind):
        if kind!='cpu':
            with base(kind) as k:yield k
            return
        while True:
            a.guard()
            cfg=a.read(ROOT/'limits.json')
            h=a.read(ROOT/'health.json')
            n=min(allowance(h),int(cfg.get('spare_ceiling',3)))
            assert 0<=n<=5 and int(cfg['cpu'])<=3
            for i in range(n):
                with (a.LOCKS/('cpu'+str(i))).open('a')as fp:
                    try:fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except BlockingIOError:continue
                    with reserve(i)as k:yield k
                    return
            time.sleep(.06+random.random()*.17)
    a.lane=bounded
    a._resources17=True
if __name__=='__main__':
    import sys
    os.nice(10)
    apply()
    from train import execute
    execute(int(sys.argv[1]),sys.argv[2],sys.argv[3],int(sys.argv[4]))
