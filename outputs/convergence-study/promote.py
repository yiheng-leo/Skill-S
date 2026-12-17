"""Promote the richer secondary schedule only after two development wins."""
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from adaptive import final
from train import ROOT,save,train

if __name__=='__main__':
    while (seed17:=final(17)) is None:sleep(5)
    seed18=None
    if seed17[1]>seed17[0]:
        while (seed18:=final(18)) is None:sleep(5)
    promote=seed18 is not None and seed18[1]>seed18[0]
    save(ROOT/'skills'/'promotion-decision.json',dict(seed17=seed17,seed18=seed18,promote=promote))
    if promote:
        with ThreadPoolExecutor(3) as ex:
            tasks=[ex.submit(train,seed,'sequential',6,'tracefeedback') for seed in (42,43,44)]
            for t in tasks:t.result()
    print('secondary confirmation runs promoted:',promote,flush=True)
