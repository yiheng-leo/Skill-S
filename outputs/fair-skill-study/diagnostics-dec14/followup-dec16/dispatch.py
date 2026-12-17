"""Bounded dispatch only. Requires explicit seed IDs. It never starts a later stage."""
import os,sys,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
os.umask(0o077)
if __name__=='__main__':
    if sys.argv[1]=='worker':
        import trial as t
        assert (HERE/'manifest.json').exists()
        t.verify()
        s=int(sys.argv[2])
        if s in t.CONF:assert (HERE/'choice.json').exists()
        t.run(s)
        raise SystemExit(0)
    os.nice(10)
    ids=[int(v)for v in sys.argv[1:]]
    assert ids and len(set(ids))==len(ids)
    def work(seed):
        print('start',seed,time.strftime('%F %T'),flush=True)
        with (HERE/f'run-{seed}.log').open('a',buffering=1)as out:
            job=subprocess.run([sys.executable,'-Bu',str(HERE/'dispatch.py'),'worker',str(seed)],cwd=HERE,stdout=out,stderr=subprocess.STDOUT)
        print('finished',seed,job.returncode,time.strftime('%F %T'),flush=True)
        return job.returncode
    with ThreadPoolExecutor(3)as pool:
        codes=list(pool.map(work,ids))
    raise SystemExit(int(any(codes)))

