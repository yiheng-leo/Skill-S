"""Complete the remaining two registered starter conditions only.
Retain the gateway's 30M train / 10M readout limits per repeat, pooling
all outer methods and conditions for that seed. Recount existing receipts
including the interrupted chain. Never change scoring, cases, requests,
cache identity, receipt history, provider limits or per-method slots.
"""
import outer as x
import json, fcntl, sys, hashlib
from cityu import LIMITS
from collections import Counter
from pathlib import Path
D=x.D

def account(relative,arm,*,required=False):
    p=Path(relative).parts
    if p[0]!='requests' or p[1] not in ('ops','impl'):
        if required:raise ValueError('Non-outer call')
        return arm
    seed=int(p[3])
    if seed not in x.SEEDS:raise ValueError('Unregistered repeat')
    phase='readout' if p[2]=='readout' else 'train'
    key=f'dec14-{seed}/all-methods/{phase}'
    if p[1]=='ops':
        if not p[2].startswith('d14-'):raise ValueError('Unknown condition')
        original='operator-'+p[2].split('-')[-3]+'/train' if not p[2].endswith('-set-3') else 'operator-set/train'
    else:
        if p[2] not in ('readout','train'):raise ValueError('Unknown phase')
        original='inner/train'
    if arm not in (original,key):raise ValueError((arm,original,relative))
    return key

class RepeatGateway(x.Gateway):
    def _count(self,row):
        return super()._count(dict(row,arm=account(row['path'],row['arm'])))
    def request(self,payload,path,kind,arm):
        key=account(path.relative_to(D),arm,required=True)
        if path.exists():
            # Existing receipts must still match the original signature and namespace.
            stored=x.read(path)['arm']
            if stored not in (key,arm):raise ValueError('Cached arm mismatch')
            key=stored
        return super().request(payload,path,kind,key)

def check():
    c=Counter()
    for line in (D/'usage.jsonl').read_text().splitlines():
        r=json.loads(line)
        key=account(r['path'],r['arm'])
        c[key]+=r['input_tokens']+r['output_tokens']
    for s in x.SEEDS:
        for role in ('train','readout'):
            key=f'dec14-{s}/all-methods/{role}'
            assert 0<c[key]<=LIMITS[role]
            print(key,c[key],'/',LIMITS[role])
    return c
if __name__=='__main__':
    x.verify()
    with (D/'outer.lock').open('a')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior=check()
        if '--check' in sys.argv:sys.exit(0)
        x.health()
        x.freeze()
        x.lock(D/'accounting-policy.json',dict(file_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
          scope='Unfinished minimal and A-strict at 36 only. All old outer receipts count. Keep the original per-repeat train and readout token caps, combining methods within each repeat. The initial smoke client grouped all seeds together and labelled readout as train.',limits=LIMITS))
        x.env._GW=RepeatGateway(D)
        assert x.env._GW.spent==prior
        for i in (3,4):x.batch(i)
        assert x.env._GW.spent==check()

