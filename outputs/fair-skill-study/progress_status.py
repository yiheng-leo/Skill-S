import json,sys
from pathlib import Path
from collections import Counter
from datetime import datetime
root=Path(__file__).resolve().parent
def brief():
    status=json.loads((root/'wiki-study/resources/latest.json').read_text())
    print(status['at'],'cpu idle',status['idle'],'memory',status['mem_pct'],'space',status['free_GiB'],'study MiB',status['study_MiB'],'pause',status['paused_for'])
    counts=Counter()
    for i,line in enumerate(open(root/'usage.jsonl')):
        if i>=8713: counts[json.loads(line)['arm'].split('/')[0].replace('fair-','')]+=1
    print('new',sum(counts.values()),dict(counts))
    for arm in ['wiki','wiki-peer','procedure','paired','neutral-skills']:
        states=[]
        for f in sorted((root/arm).glob('seed-*/state.json')):
            d=json.loads(f.read_text())
            states.append(f.parent.name[5:]+':'+str(len(d['history'])))
        print(arm,' '.join(states))
    print('native chains',len(list((root/'neutral-native').glob('seed-*/chain-*/final.json'))))
    for d in ('neutral-study','wiki-study'):
        print(d, [str(x.parent.relative_to(root/d)) for x in (root/d).rglob('results.json')])
    for f in ['neutral*','paired*','procedure*','wiki*','contract','detail']:
        for x in (root/'logs').glob(f+'.log'):
            tail=x.read_text(errors='replace')[-950:]
            if 'Traceback' in tail or 'Error:' in tail[-300:]:print(x.name,tail[-130:])
if __name__=='__main__':brief()
