"""Extend only still-improving primary seeds, using development outcomes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep
import json
from train import ROOT,train
def maybe_extend(seed):
    primary=ROOT/'skills'/f'{seed}-sequential.json'
    while not primary.exists() or len(json.loads(primary.read_text())['history'])!=21:
        sleep(5)
    train(seed,'sequential',12,extension=True)
    summary=json.loads((ROOT/'extensions'/f'{seed}.json').read_text())
    print(seed,summary['stop_reason'],summary['stop_round'],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(3) as ex:list(ex.map(maybe_extend,(42,43,44)))
