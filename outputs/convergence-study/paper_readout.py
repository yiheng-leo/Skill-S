import time
from concurrent.futures import ThreadPoolExecutor
from repeat_text import check
from readout import ROOT, load, read_one, SEEDS
def run(seed):
    f=load(ROOT/'opt-full'/f'seed-{seed}'/'frozen.json')
    for b in ('21','27'):
        tag='SkillOpt-paper' if b=='21' else 'SkillOpt-paper-27'
        read_one((tag,str(seed),f[b]['docs']))
    check(('SkillOpt-paper',str(seed),f['21']['docs']))
if __name__=='__main__':
    while not (ROOT/'open-audit.flag').exists():time.sleep(8)
    with ThreadPoolExecutor(3) as ex:list(ex.map(run,SEEDS))
