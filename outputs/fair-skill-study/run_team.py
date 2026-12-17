"""Run each independently seeded team and compare it with the locked native control."""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from run_study import ROOT, train
from assess import SEEDS

if __name__ == '__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(train, [(f'team-{s}', ['fair_team_train.py',str(s)]) for s in SEEDS]))
    subprocess.run([sys.executable,'team_confirm.py'],cwd=ROOT,check=True)
