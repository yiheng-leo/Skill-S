"""Bounded local workers for a single paired seed. No task runs on import."""
import os,sys,time,subprocess,sqlite3,concurrent.futures,json,shutil,fcntl
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.umask(0o077)
def ready(start):
    path=ROOT/'runs/91801'/start/'records.db'
    if not path.exists():return False
    with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True,timeout=30)as d:
        return d.execute("select count(*)from roll where tag like 'impl/train/000_/%' and cast(substr(tag,12,4)as int)<3").fetchone()[0]==3
def guard():
    if (ROOT/'STOP').exists() or shutil.disk_usage(ROOT).free<40.25*2**30:raise SystemExit('Paused safely')
def dispatch(args):
    seed,start,who,rounds=args
    work=ROOT/'runs'/str(seed)/start
    work.mkdir(exist_ok=True,parents=True)
    if seed==91801:
        while not ready(start):guard();time.sleep(5)
    guard()
    print('Beginning',seed,start,who,rounds,time.ctime(),flush=True)
    with (work/f'{who}.log').open('a',buffering=1)as log:
        job=subprocess.run([sys.executable,'-Bu',str(ROOT/'capacity.py'),str(seed),start,str(who),str(rounds)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    print('Ended',seed,start,who,job.returncode,time.ctime(),flush=True)
    return job.returncode
def run(jobs):
    with concurrent.futures.ThreadPoolExecutor(max_workers=8)as pool:
        pending=[pool.submit(dispatch,j)for j in jobs]
        codes=[p.result()for p in concurrent.futures.as_completed(pending)]
    return any(codes)
if __name__=='__main__':
    seed=int(sys.argv[1])
    assert seed in [91801,91802,91803]
    if seed!=91801:assert (ROOT/'seed1-budget.json').exists()
    with (ROOT/f'.run-{seed}').open('a')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sys.exit(run([(seed,a,k,21)for a in ['simple','detailed']for k in ['set','0','1','2']]))

