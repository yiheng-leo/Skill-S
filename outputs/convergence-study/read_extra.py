from readout import ROOT,load,read_one
from concurrent.futures import ThreadPoolExecutor
import time
from repeat_text import run
if __name__=='__main__':
    while not (ROOT/'open-audit.flag').exists():time.sleep(8)
    jobs=[(m+'-archive',s,x['docs']) for m,bank in load(ROOT/'archive-freeze.json').items() for s,x in bank.items()]
    if (ROOT/'rich-freeze.json').exists():jobs.extend(('Skill-S-rich',s,docs) for s,docs in load(ROOT/'rich-freeze.json').items())
    with ThreadPoolExecutor(3) as ex:list(ex.map(read_one,jobs))
    run()
