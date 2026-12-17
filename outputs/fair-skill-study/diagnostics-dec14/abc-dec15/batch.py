"""One worker per seed. All workers share the four HTTP slots and the WASI lock."""
from pathlib import Path
import os,sys,subprocess,time,threading,fcntl
from concurrent.futures import ThreadPoolExecutor,as_completed
HERE=Path(__file__).resolve().parent
os.umask(0o077)
if sys.argv[1]=='worker':
    import core
    sys.argv.pop(1)
    core.main()
    raise SystemExit(0)
os.nice(10)
def worker(group):
    args=group.split(',')
    name='_'.join(args).replace(':','-')
    assert all(v.replace(':','').isalnum()for v in args)
    print('start',name,time.strftime('%Y-%m-%d %H:%M:%S'),flush=True)
    with open(HERE/(name+'.log'),'a',buffering=1) as out:
        r=subprocess.run([sys.executable,'-Bu',str(HERE/'batch.py'),'worker',*args],cwd=HERE,stdout=out,stderr=subprocess.STDOUT)
    print('finished',name,r.returncode,time.strftime('%Y-%m-%d %H:%M:%S'),flush=True)
    return r.returncode
with ThreadPoolExecutor(4) as ex:
    jobs=[ex.submit(worker,task) for task in sys.argv[1:]]
    codes=[f.result() for f in as_completed(jobs)]
    sys.exit(int(any(codes)))

