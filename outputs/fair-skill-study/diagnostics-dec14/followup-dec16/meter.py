"""Audit new response counts and failed network attempts without reading keys or message content."""
from collections import Counter
from pathlib import Path
import json,csv,sys
BASE=Path(__file__).resolve().parent
PILOT=(91501,91502,91503)
EARLY=PILOT+(91601,91602,91603)
FRESH=tuple(range(91701,91707))
SOURCES={'dev':PILOT,'confirm':FRESH,'rules':EARLY,'allocation':EARLY,'token':EARLY,'paired':EARLY,
         'flow':FRESH,'independent':FRESH,'context':FRESH,'depth':FRESH,'screen':FRESH}
def folders(phase,seed):
    if phase in ('dev','confirm'):return [BASE/f'seed-{seed}']
    if phase=='paired':return [BASE/'rewrite-check'/a/str(seed)for a in ('original','clarified')]
    sub='token-window'if phase=='token'else phase
    return [BASE/sub/str(seed)]
def rows(f):
    if f.is_file():
        with f.open()as stream:
            for line in stream:
                assert line.endswith('\n')
                yield json.loads(line)
def analyze(folder):
    d=Counter()
    ledger={}
    for z in rows(folder/'usage.jsonl'):
        tag=z['path']
        assert tag not in ledger
        ledger[tag]=z['at']
        d['calls']+=1
        d['input_tokens']+=z['input_tokens']
        d['output_tokens']+=z['output_tokens']
    retry=Counter()
    for z in rows(folder/'provider_events.jsonl'):
        tag=z['path']
        retry[tag]+=1
        d['transport_events' if z.get('event')=='transport'else 'other_events']+=1
    d['requests_retried']=len(retry)
    d['without_final_receipt']=sum(k not in ledger for k in retry)
    return d
def audit(final):
    totals=[]
    for phase,seeds in SOURCES.items():
        marker='end.json'if phase in ('dev','confirm')else 'done.json'
        table='context_seeds'if phase=='context'else phase+'_physical'
        file=BASE/'tables'/(table+'.csv')
        if final:assert file.exists(),file.name
        if file.exists():
            with file.open()as f: prior={int(x['seed']):x for x in csv.DictReader(f)}
        else:prior={}
        for s in seeds:
            subset=folders(phase,s)
            ready=all((f/marker).is_file()for f in subset)
            if final:assert ready,(phase,s)
            if not ready:continue
            z=sum((analyze(f)for f in subset),Counter())
            r={'study':phase,'seed':s,**{k:z[k]for k in ('calls','input_tokens','output_tokens','requests_retried','transport_events','other_events','without_final_receipt')}}
            r['metered_tokens']=r['input_tokens']+r['output_tokens']
            if s in prior or final:
                label='paid_calls'if phase=='context'else 'calls'
                count='paid_tokens'if phase=='context'else ('tokens'if phase in ('dev','confirm')else'total_tokens')
                assert int(prior[s][label])==r['calls'] and int(prior[s][count])==r['metered_tokens'],(phase,s)
            assert r['without_final_receipt']==0,(phase,s,r)
            totals.append(r)
    print('Checked',len(totals),'completed seed records. Metered receipts, tokens, requests needing retries, transport events, other events')
    print([sum(v[k]for v in totals)for k in ('calls','metered_tokens','requests_retried','transport_events','other_events')])
    if final:assert len(totals)==sum(map(len,SOURCES.values()))
    return totals
if __name__=='__main__':
    assert sys.argv[1:]in ([],['--final'])
    final='--final'in sys.argv
    z=audit(final)
    if final:
        dest=BASE/'tables'/'metering.csv'
        p=dest.with_suffix('.building')
        with p.open('w',newline='')as stream:
            w=csv.DictWriter(stream,fieldnames=z[0])
            w.writeheader();w.writerows(z)
        p.replace(dest)

