"""Independent replication. Both operators are imported verbatim from the archived mechanism pilot."""
from mechanism import author
from forward_skill import choose,merit,alg,env
from confirm_native import check_inputs,disk_guard,COMMON,SEEDS,OUT
from unittest.mock import patch
from pathlib import Path
import sys,time
ARM='fair-confirm-skill'
def train(seed):
    assert seed in SEEDS
    start=check_inputs()
    orig=env.llm
    def monitored(*a,**kw):
        disk_guard()
        monitor=OUT.parent/'wiki-study/resources'
        if time.time()-(monitor/'latest.json').stat().st_mtime>180 or (monitor/'finished').exists():raise SystemExit('Resource guard needed')
        return orig(*a,**kw)
    with patch.object(alg,'choose',choose),patch.object(alg,'merit',merit),patch.object(env,'llm',monitored):
        alg.train(env,seed,OUT/f'seed-{seed}'/'set',arm=ARM,common=COMMON,starters=start,author=author)
if __name__=='__main__':train(int(sys.argv[1]))
