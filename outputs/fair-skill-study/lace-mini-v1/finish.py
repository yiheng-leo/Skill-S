"""Queue the bounded readout and separate repair diagnostic after all 30 proposals."""
from operators import *
import subprocess
def call(*args):
    disk()
    print('launching',args,flush=True)
    subprocess.run([sys.executable,'-B',*args],cwd=OUT,check=True)
if __name__=='__main__':
    with (OUT/'finish.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_NB|fcntl.LOCK_EX)
        with (OUT/'train.lock').open('a') as done:fcntl.flock(done,fcntl.LOCK_SH)
        assert len(list((OUT/'trials').glob('*.json')))==30
        call('select_teams.py','freeze')
        p=read(OUT/'frozen.json')
        print('New calls at most',p['calls']+20,flush=True)
        assert p['calls']<=324
        call('evaluate.py','run')
        call('analyze.py')
        call('rank_check.py')
        call('verify_guard.py','run')
        call('repair.py','run')
