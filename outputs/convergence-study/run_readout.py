"""Wait for a frozen train-only result in all registered arms before opening the audit panel."""
import os
import time
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from readout import ROOT, SEEDS, METHODS, load, freeze, read_one
def ready():
    try:
        return all(len(load(ROOT/'skills'/f'{s}-sequential.json')['candidates'])==21
                   and len(load(ROOT/'control'/f'{s}.json'))==21
                   and len(load(ROOT/'opt'/f'seed-{s}'/'history.json'))==21 for s in SEEDS) and (ROOT/'opt-full/frozen.json').exists() and (ROOT/'open-audit.flag').exists()
    except FileNotFoundError:return False
if __name__=='__main__':
    while not ready():time.sleep(10)
    freeze()
    rows=load(ROOT/'frozen.json')
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(read_one,[(m,s,v['docs']) for m,d in rows.items() for s,v in d.items()]))
    from supplemental_readout import analyze
    analyze()
    from figures import curves
    from summarize import report
    from compare_cases import make
    curves();report();make()
    print('Primary and supplemental test readout complete.',flush=True)
