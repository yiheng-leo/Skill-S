"""Usage ledger only. Counts returned model usage, not provider invoices, fees or Codex."""
from pathlib import Path
from collections import defaultdict,Counter
import json,csv
HERE=Path(__file__).resolve().parent
UP=HERE.parent.parent
PROJECT=Path(__file__).resolve().parents[3]
groups=defaultdict(Counter)
def add(k,a,b):
    assert a>=0 and b>=0
    groups[k].update(calls=1,input=a,output=b,total=a+b)
def receipt(k,row):
    x=row['usage'];a=x['prompt_tokens'];b=x['completion_tokens']
    assert a+b==x['total_tokens']
    add(k,a,b)
for f in sorted((PROJECT/'runs').glob('*/model_calls.jsonl')):
    for l in f.read_text().splitlines():receipt(f.parent.name,json.loads(l))
seen={}
for f in sorted((PROJECT/'experiments/motivation/runs').rglob('*.json')):
    r=json.loads(f.read_text())
    if not isinstance(r,dict) or 'usage' not in r:continue
    receipt('motivation-TSP',r)
    seen.setdefault(r['completion_id'],r['usage']['total_tokens'])
for f in sorted((PROJECT/'runs').glob('*/usage.jsonl'))+sorted(UP.glob('*/usage.jsonl')):
    past=set()
    for l in f.read_text().splitlines():
        r=json.loads(l);key=f.parent.name
        assert r['path'] not in past
        past.add(r['path'])
        if key=='fair-skill-study':
            ns=r['path'].split('/')[1]
            if ns.startswith('lace-rounds-v1'):continue
            if ns=='mini-set-v1':key=ns
            elif ns.startswith('lace-'):key='lace pilots'
            elif ns.startswith('fair-confirm-'):key='matched controls'
            elif ns.startswith('fair-forward-'):key='forward'
            elif ns.startswith('fair-neutral-'):key='neutral'
            else:key='remaining fair-skill-study'
        elif key=='smoke-compare':key+=' '+r['arm'].split('/')[1]
        add(key,r['input_tokens'],r['output_tokens'])
total=sum(groups.values(),Counter())
for k,r in groups.items():print(k,r['calls'],r['total'])
print('TOTAL through before lace-rounds-v1',total,'motivation distinct',len(seen),sum(seen.values()))
with (HERE/'prior-token-usage.csv').open('w',encoding='utf-8-sig',newline='') as o:
    w=csv.writer(o);w.writerow(['experiment','returned_requests','input_tokens','output_tokens','total_tokens'])
    for k,r in [*groups.items(),('TOTAL before lace-rounds-v1',total)]:w.writerow([k,*[r[x] for x in ['calls','input','output','total']]])

