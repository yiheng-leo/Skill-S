"""Freeze selection winners of two prespecified supplemental budgets; exclude test data."""
import json
import statistics as st
from pathlib import Path
from opt import save
ROOT=Path(__file__).resolve().parent
def main(seed=42):
    target=ROOT/'opt-full'/f'seed-{seed}'
    by_slot=[json.loads((target/f'chain-{s}'/'history.json').read_text()) for s in range(3)]
    assert [len(x) for x in by_slot]==[9]*3
    portfolios=[[by_slot[s][g] for s in range(3)] for g in range(9)]
    values=[st.mean([max(v) for v in zip(*(s['selection'] for s in pop),strict=True)]) for pop in portfolios]
    save(target/'portfolios.json',[[{k:d[k] for k in ('skill','sources','selection','design')} for d in pop] for pop in portfolios])
    frozen={}
    for budget in (21,27):
        winning=max(range(budget//3),key=values.__getitem__)
        frozen[str(budget)]={'round':winning,'scores':values[:budget//3],'docs':[{k:d[k] for k in ('skill','sources','selection','design')} for d in portfolios[winning]]}
    save(target/'frozen.json',frozen)
    print('Selection curves:',values)
if __name__=='__main__':
    import sys
    main(int(sys.argv[1]) if len(sys.argv)>1 else 42)
