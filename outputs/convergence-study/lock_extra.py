"""Materialize every primary and secondary selection before any held-out evaluation."""
from pathlib import Path
import time
from readout import ROOT,load,freeze,save,pick,SEEDS
from archive_readout import freeze_archive
def wait():
    while True:
        try:
            decision=load(ROOT/'skills'/'promotion-decision.json')
            complete=all(len(load(ROOT/'skills'/f'{s}-sequential.json')['candidates'])==21 and len(load(ROOT/'opt'/f'seed-{s}'/'history.json'))==21 and len(load(ROOT/'control'/f'{s}.json'))==21 for s in SEEDS)
            if complete and all((ROOT/'opt-full'/f'seed-{s}'/'frozen.json').exists() for s in SEEDS):
                if decision['promote']:
                    richer={}
                    for s in SEEDS:
                        data=load(ROOT/'skills'/f'{s}-sequential-tracefeedback.json')
                        if len(data['history'])!=21:break
                        docs={d['id']:d for d in data['candidates']}
                        sets=[[docs[k] for k in r['retained']] for r in data['history'][2::3]]
                        richer[str(s)]=max(sets,key=pick)
                    if len(richer)!=3:time.sleep(8);continue
                    save(ROOT/'rich-freeze.json',richer)
                freeze();freeze_archive()
                (ROOT/'open-audit.flag').write_text('All primary, secondary and archive teams locked on selection data.\n')
                return
        except FileNotFoundError:pass
        time.sleep(8)
if __name__=='__main__':wait()
