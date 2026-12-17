"""One study, organized into resumable phases. No changes to the signed methods or budgets.

Training and testing stay separate. All dispatch uses the same file locks as the original
seed and obeys the user's two-local-evaluator limit. There are no unattended retry loops.
"""
import os,sys,subprocess,json,time,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parent
os.umask(0o077)
def sanity():
    assert __debug__
    d=json.loads((ROOT/'limits.json').read_text())
    if not (0<d['cpu']<=2 and 0<d['spare_ceiling']<=2 and 0<d['network']<=10):
        raise RuntimeError('Check resource policy')
    if min(shutil.disk_usage(ROOT).free/2**30,shutil.disk_usage(ROOT.parents[3]).free/2**30)<=40.25:
        raise RuntimeError('Less than 40.25 GiB available')
    if (ROOT/'STOP').exists() or (ROOT.parent/'STOP').exists():raise RuntimeError('Manual pause')
def call(script,*args):
    sanity()
    tag='.'.join(map(str,[script,*args])).replace('.py','')
    path=ROOT/'logs'/(tag+'.log')
    path.parent.mkdir(exist_ok=True)
    print(time.ctime(),'Begin',tag,flush=True)
    with path.open('a',buffering=1)as out:
        cmd=[sys.executable,'-Bu',str(ROOT/script),*map(str,args)]
        result=subprocess.run(cmd,cwd=ROOT,stdout=out,stderr=subprocess.STDOUT)
    if result.returncode:raise RuntimeError(f'{tag} stopped ({result.returncode}). See {path.name}')
    print(time.ctime(),'Done',tag,flush=True)
def paths(seed,a):return ROOT/f'runs/{seed}'/a
def missing(seed,a):
    p=paths(seed,a)
    todo=[]if (p/'set/g020.json').exists()else [(seed,a,'set',21)]
    for j in range(3):
        if not (p/f'opt/{j}/e021.json').exists():todo.append((seed,a,str(j),21))
    return todo
def seal_first():
    if any(missing(91801,a)for a in ('simple','detailed')):raise RuntimeError('Seed 1 is still in progress')
    call('account.py','calibrate')
    call('preview36.py','confirm')
def finish_start(seed,a):
    p=paths(seed,a)
    assert not missing(seed,a)
    if seed!=91801 and not (p/'match.json').exists():call('account.py','extend',seed,a)
    if not (p/'results.json').exists():call('readout20.py',seed,a)
def train_later(seed):
    from launch import dispatch
    assert seed in (91802,91803) and (ROOT/'seed1-budget.json').is_file()
    sanity()
    # Use a single paired seed of training at a time. A longer chain must finish,
    # and an entire start must be saved before its own cost match can begin.
    jobs={a:missing(seed,a)for a in ('simple','detailed')}
    with ThreadPoolExecutor(max_workers=8)as pool,ThreadPoolExecutor(2)as final:
        running={pool.submit(dispatch,job):job for a in jobs for job in jobs[a]}
        completed={a:final.submit(finish_start,seed,a)for a in jobs if not jobs[a]}
        failed=[]
        for result in as_completed(running):
            job=running[result];a=job[1]
            jobs[a].remove(job)
            if result.result()!=0:
                failed.append(job)
            if not jobs[a] and not missing(seed,a):
                completed[a]=final.submit(finish_start,seed,a)
        for task in completed.values():task.result()
        if failed or len(completed)!=2:raise RuntimeError(f'Check these workers before resuming {failed}')
def verify(seed):
    call('receipt_audit.py',seed,'--complete')
    call('audit.py',seed,'complete')
def first_readout():
    with ThreadPoolExecutor(2)as pool:
        done=[pool.submit(finish_start,91801,a)for a in ('simple','detailed')]
        for t in done:t.result()
    # The later seed can already be training. Use one of the two shared lanes
    # for local verification and typesetting, then immediately release it.
    import inner20
    with inner20.lane('cpu'):
        verify(91801)
        call('publication.py',1)
def run():
    import fcntl
    with (ROOT/'.stages.lock').open('a')as lk:
        fcntl.flock(lk,fcntl.LOCK_EX|fcntl.LOCK_NB)
        seal_first()
        with ThreadPoolExecutor(1)as first:
            done=first.submit(first_readout)
            train_later(91802)
            done.result()
        verify(91802)
        call('publication.py',2)
        train_later(91803)
        verify(91803)
        call('summarize.py')
        call('publication.py',3)
    print('All training, test, and ledger checks complete.')
if __name__=='__main__':
    if sys.argv[1:]==['status']:
        sanity()
        for seed in range(91801,91804):
            print(seed,[len(missing(seed,a))for a in ('simple','detailed')])
    elif sys.argv[1:]==['after-first']:
        run()
    else:raise SystemExit('Choose status or after-first')

