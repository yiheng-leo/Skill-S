"""Reconstruct the completed repeat-2 BP trajectory solely from its 45 paid replies."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import tempfile

from native_adapter import digest
from native_backend import BASELINES, _episode
from skill_s.evaluation import reference_cost
from skill_s.experiment import save

DEFAULT = Path(__file__).resolve().parents[2] / 'runs/smoke-compare'
STAGE = Path('repeat-2/native/history-07/readout/bp/replica-1')
PREVIOUS = Path('repeat-2/native/history-07/training/episode-3-cvrp/complete')
PROTOCOL = 'e786acc4f4eae67689e2aa217e3c3debafd83b3717fc5bb14226985b7e6e1b10'
MANIFEST = '864ce85da7118c0e31b55c1ae49365c31371d46df7085fa15c231f7bb7869613'
SOURCE = '4718e44786b3fc4db3b254d7cc79f9a12465965019ff2ad4fc4ba07c544aadbf'
TRANSCRIPT = '4709044adbaf88b1abed2c49fd9d5f3155327bac9815fa771c2dc94da556ef7f'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(path):
    return {str(p.relative_to(path)):file_sha(p) for p in sorted(path.rglob('*')) if p.is_file()}


class ReplayClient:
    def __init__(self, provider, model):
        self.provider=provider
        self.model=model
        self.calls=[]
        self.actions=Counter()

    def chat(self,messages,tools,path,max_tokens):
        # The NativeClient path signs the original message sequence, schema, and role.
        index=len(self.calls)+1
        source=self.provider/path.name
        check(source.is_file() and path.name.startswith(f'call-{index:04}-'),
              f'No exact cached request matches native turn {index}.')
        saved=json.loads(source.read_text())
        check(saved['arm']=='repeat-2/AlgoEvo/readout','Wrong owner of cached response.')
        req={'model':self.model,'messages':messages,'max_tokens':max_tokens}
        if tools: req['tools']=tools
        check(req==saved['request'],'Native replay request content differs.')
        encoded=json.dumps(req,sort_keys=True,ensure_ascii=False).encode()
        check(hashlib.sha256(encoded).hexdigest()==saved['signature'],'Original gateway signature differs.')
        completion=saved['completion']
        calls=completion['choices'][0]['message'].get('tool_calls') or []
        names=[c['function']['name'] for c in calls]
        check(all(n in ('inspect','edit') for n in names),'Found a scoring, probing or unexpected tool.')
        self.actions.update(names)
        self.calls.append(path.name)
        return completion


def recover(root,publish):
    root=root.resolve()
    stage=root/STAGE
    frozen=root/PREVIOUS
    check(file_sha(root/'protocol.json')==PROTOCOL,'Experiment declaration changed.')
    check(file_sha(root/'data-manifest.json')==MANIFEST,'Case declaration changed.')
    frozen_hash=digest(inventory(frozen))
    check(frozen_hash==SOURCE,'Original frozen source snapshot changed.')
    provider=stage/'provider'
    files=inventory(provider)
    check(len(files)==45 and digest(files)==TRANSCRIPT,'Original 45 response files changed.')
    declaration=json.loads((root/'protocol.json').read_text())
    model=declaration['model']
    budget=declaration['inner_drafts_including_initial']
    seed=declaration['repeat_seeds'][1]+997*6
    data=json.loads((root/'data-manifest.json').read_text())
    cases=data['instances']['practice']['bp']
    refs=data['reference_objectives']['practice']['bp']
    prior=json.loads((frozen/'summary.json').read_text())
    signature=digest(['bp',cases,refs,budget,seed,'bp_practice',False,None,None,prior['signature']])
    target=stage/'complete'
    if target.exists():
        old=json.loads((target/'summary.json').read_text())
        check(old['signature']==signature and old['scored_submissions']==0 and old['source'] is None
              and old['recovery']['transcript_sha256']==TRANSCRIPT,'Another stage already exists.')
        return old
    client=ReplayClient(provider,model)
    baseline_calls=0

    def fixed_reference(source, seen):
        # All original generated programs were never submitted. The only allowed
        # local computation here is the trusted, deterministic packing reference.
        nonlocal baseline_calls
        check(baseline_calls==0 and source==BASELINES['bp'] and seen==cases,
              'Replay attempted to score anything other than the fixed baseline.')
        recomputed=[reference_cost(case) for case in cases]
        check(recomputed==refs,'Data-manifest reference differs from trusted best fit.')
        baseline_calls+=1
        return [{'cost':value} for value in recomputed]

    with tempfile.TemporaryDirectory(prefix='replay-',dir=stage if publish else None) as tmp:
        scratch=Path(tmp)/'stage'
        row=_episode(scratch,'bp',cases,refs,budget,frozen,client,seed,'bp_practice',False,
                     execute=fixed_reference)
        check(len(client.calls)==45 and set(client.calls)==set(files),'Not all 45 calls replayed.')
        check(client.actions==Counter(inspect=2,edit=2),'Tool call totals differ.')
        check(row['signature']==signature and row['turns_used']==45 and row['turn_ceiling']==45
              and row['stop_reason']=='turn ceiling reached (45)','Wrong readout ceiling or signature.')
        check(row['source'] is None and row['scored_submissions']==0 and row['unused_submissions']==3
              and row['probes']==0 and baseline_calls==1,'Wrong measured result.')
        check(digest(inventory(frozen))==frozen_hash,'Frozen training state changed.')
        row['recovery']={'method':'exact cache-only transcript replay','transcript_sha256':TRANSCRIPT,
                         'frozen_source_sha256':SOURCE,'protocol_sha256':PROTOCOL,'manifest_sha256':MANIFEST,
                         'original_saved_replies':45,'new_provider_calls':0,'tool_action_counts':dict(client.actions),
                         'fixed_reference_recomputed_by':'trusted deterministic best fit',
                         'native_adapter_sha256':file_sha(Path(__file__).with_name('native_adapter.py')),
                         'native_backend_sha256':file_sha(Path(__file__).with_name('native_backend.py'))}
        save(scratch/'complete'/'summary.json',row)
        if publish: os.rename(scratch/'complete',target)
    return row


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=DEFAULT)
    parser.add_argument('--publish',action='store_true',help='Atomically install the verified stage.')
    args=parser.parse_args()
    row=recover(args.root,args.publish)
    print(json.dumps({k:row[k] for k in ('source','scored_submissions','unused_submissions',
                                           'turns_used','stop_reason','recovery')},indent=2))
