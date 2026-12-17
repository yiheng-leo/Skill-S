"""Reduce lucky implementation effects: average independent scores per skill and case, then take best skill."""
from concurrent.futures import ThreadPoolExecutor
import hashlib,statistics as st
from readout import ROOT, load, save, metrics, fresh_record, evaluate, score_audit
def check(arg):
    m,seed,docs=arg
    path=ROOT/'repeated'/f'{m}-{seed}.json'
    if path.exists():return
    ds=[]
    for doc in docs:
        digest=hashlib.sha256(doc['skill'].encode()).hexdigest()[:24]
        base=score_audit(fresh_record(doc,seed))
        draws=[base]+[score_audit(evaluate(f'readout-repeat/{k}/{seed}/{digest}',doc['skill'])) for k in (2,3)]
        ds.append(draws)
    per_skill=[[st.mean(v) for v in zip(*d,strict=True)] for d in ds]
    per_draw=[metrics([d[n] for d in ds])['mean'] for n in range(3)]
    save(path,dict(method=m,seed=seed,metrics=metrics(per_skill),oracle_separately_per_draw=per_draw,raw=ds))
def run():
    frozen=load(ROOT/'frozen.json')
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(check,[(m,s,r['docs']) for m,bank in frozen.items() if m!='Fixed text' for s,r in bank.items()]))
if __name__=='__main__':run()
