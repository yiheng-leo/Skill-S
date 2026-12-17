"""Shared model and frozen-code evaluator for both arms of the matched skill study."""
import contextlib
import fcntl
import hashlib
import inspect
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]/'work'
sys.path.append(str(WORK/'smoke_compare'))
from cityu import Gateway, MODEL, strip_fence
from backend import _lock_file
from skill_s import benchmarks, evaluation
from skill_s.experiment import save
from wasm_cpython import SHA256
FAMILIES=('tsp','cvrp','bp')
INVALID=-100.
COUNTS={'design':28,'selection':12}
STARTERS=json.loads((ROOT/'starters.json').read_text())

def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def datasets():
    data={}
    for split,count in COUNTS.items():
        items=[]
        for i in range(count):
            for j,family in enumerate(FAMILIES):
                group=i%2
                seed=int(digest(['matched-skills-1212-v1',split,family,i])[:12],16)
                # Every block of four crosses size and distribution.
                larger=(i//2)%2
                if family=='tsp':
                    label=('uniform','clustered')[group]
                    v=benchmarks.tsp((20,36)[larger],seed=seed,distribution=label)
                elif family=='cvrp':
                    label=('normal-capacity','tight-capacity')[group]
                    v=benchmarks.cvrp((16,28)[larger],seed=seed,capacity=(40,18)[group])
                else:
                    label=('small-items','larger-items')[group]
                    v=benchmarks.bin_packing((40,64)[larger],seed=seed,scale=(32,58)[group])
                items.append(dict(v,group=label,id=f'{split}-{family}-{i+1:02d}'))
        data[split]=items
    return data

CASES=datasets()
REFS={s:[evaluation.reference_cost(i) for i in rows] for s,rows in CASES.items()}
for folder in ['locks','records','calls','scores']:(ROOT/folder).mkdir(exist_ok=True)
with _lock_file(ROOT/'locks'/'manifest'):
    if (ROOT/'instances.json').exists():
        if digest(json.loads((ROOT/'instances.json').read_text()))!=digest(CASES):raise RuntimeError('Instance signature mismatch')
    else: save(ROOT/'instances.json',CASES)

_GW=None
_GUARD=threading.Lock()
def gateway():
    global _GW
    with _GUARD:
        if _GW is None:_GW=Gateway(ROOT)
    return _GW

@contextlib.contextmanager
def network_slot():
    while True:
        for i in range(4):
            with (ROOT/'locks'/f'network-{i}').open('a') as stream:
                try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:continue
                yield
                return
        time.sleep(.05)

def llm(tag,prompt,system='Return only the requested response.',*,max_tokens=2200,temperature=.7,seed=None):
    tag=str(tag)
    path=(ROOT/'calls'/(tag+'.json')).resolve()
    path.relative_to(ROOT/'calls')
    num=int(digest(tag)[:7],16) if seed is None else int(seed)
    if tag.startswith('fair-instruct/') and '/inner/' in tag and seed is None:
        parts=tag.split('/')
        num=int(digest([parts[0],parts[1],*parts[3:]])[:7],16)
    if tag.startswith(('fair-paired-test/','fair-paired-repeat/','fair-anchored-test/','fair-anchored-repeat/')) and '/inner/' in tag and seed is None:
        parts=tag.split('/')
        num=int(digest(['fair-wiki-'+parts[0].split('-')[-1],*parts[1:4],*parts[-2:]])[:7],16)
    if tag.startswith('fair-wiki/') and '/wiki/' not in tag and seed is None:
        num=int(digest(tag.replace('fair-wiki/', 'fair-skills/', 1))[:7],16)
    if tag.startswith('fair-wiki-peer/') and seed is None:
        base = 'fair-wiki/' if '/wiki/' in tag else 'fair-skills/'
        num=int(digest(tag.replace('fair-wiki-peer/', base, 1))[:7],16)
    if tag.startswith('fair-action/') and seed is None:
        num=int(digest(tag.replace('fair-action/', 'fair-skills/', 1))[:7],16)
    if tag.startswith('fair-format/') and seed is None:
        num=int(digest(tag.replace('fair-format/', 'fair-skills/', 1))[:7],16)
    if tag.startswith('fair-procedure/') and seed is None:
        num=int(digest(tag.replace('fair-procedure/', 'fair-skills/', 1))[:7],16)
    if tag.startswith('fair-gap/') and seed is None:
        num=int(digest(tag.replace('fair-gap/', 'fair-skills/', 1))[:7],16)
    if tag.startswith('fair-teamopt/') and '/inner/' in tag and seed is None:
        num=int(digest(tag.replace('fair-teamopt/', 'fair-skillopt/', 1))[:7],16)
    if tag.startswith(('fair-neutral-readout/','fair-procedure-test/','fair-procedure-repeat/','fair-wiki-test/','fair-wiki-repeat/','fair-confirm/','fair-refit/','fair-actionpilot-draw/','fair-hybrid-confirm/','fair-team-confirm/','fair-replica-confirm/','fair-replica-team/','fair-format-confirm/','fair-gap-dev/','fair-gap-final/','fair-original-confirm/','fair-example-cold/','fair-example-dev-draw/','fair-replica-example/')) and '/inner/' in tag and seed is None:
        parts=tag.split('/')
        pairing={'fair-team-confirm':'fair-hybrid-confirm','fair-replica-team':'fair-replica-confirm','fair-format-confirm':'fair-replica-confirm','fair-original-confirm':'fair-replica-confirm','fair-replica-example':'fair-replica-confirm'}.get(parts[0],parts[0])
        pairing=pairing.replace('fair-procedure-', 'fair-wiki-')
        num=int(digest([pairing,*parts[1:4],*parts[-2:]])[:7],16)
    payload=dict(model=MODEL,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],
                 seed=num,user='fair-study-'+str(num),temperature=temperature,max_tokens=max_tokens)
    arm=tag.split('/')[0]+('/readout' if tag.startswith('fair-confirm/') else '/train')
    slot=contextlib.nullcontext() if path.is_file() else network_slot()
    with slot:
        response=gateway().request(payload,path,'heuristic' if '/inner/' in tag else 'operator',arm)
    return strip_fence(response['choices'][0]['message'].get('content') or '')

WASM=WORK/'wasmtools'/'python312.wasm'
if hashlib.sha256(WASM.read_bytes()).hexdigest()!=SHA256:raise RuntimeError('Unexpected worker binary')
HARNESS=Path(evaluation.__file__).read_text()+'''
import sys, json
source, cases = json.loads(sys.argv[1])
rows=[]
for case in cases:
    actions=[]
    try:
        namespace={"__name__":"candidate"}
        exec(compile(source,"<heuristic>","exec"),namespace)
        objective(case,namespace[ENTRY[case['family']]],record=actions)
        rows.append({"actions":actions})
    except Exception as exc:
        rows.append({"error":type(exc).__name__+": "+str(exc)[:200]})
print(json.dumps({"rows":rows}))
'''

def execute(source,cases):
    if len(cases)>8:
        return [row for i in range(0,len(cases),8) for row in execute(source,cases[i:i+8])]
    # Same WASI isolation as the project. A fresh candidate namespace is created for
    # each case; trusted host independently replays decisions before issuing a score.
    # Each fresh store sees one split and one family. Bounds apply to the entire batch.
    args=[shutil.which('node'),'--no-warnings','--v8-pool-size=1','--liftoff-only','--wasm-num-compilation-tasks=1',
          '--wasm-max-mem-pages=2048','--max-old-space-size=64',str(WORK/'wasmtools'/'runner.mjs')]
    request={'harness':HARNESS,'cases':[json.dumps([source,cases])]}
    try:
        with _lock_file(ROOT/'locks'/'cpu'):
            proc=subprocess.run(args,input=json.dumps(request),text=True,capture_output=True,
                                timeout=12,env={'PATH':'/usr/bin:/bin'})
        if proc.returncode:raise RuntimeError(f'WASI infrastructure failure (status {proc.returncode})')
        msg=json.loads(proc.stdout)[0]
        if not isinstance(msg,dict) or 'rows' not in msg:
            raise ValueError(str(msg)[:220])
        if len(msg['rows'])!=len(cases):raise ValueError('Incomplete replay')
    except (ValueError,subprocess.TimeoutExpired) as e:
        return [{'error':'Batch execution failed: '+type(e).__name__} for _ in cases]
    out=[]
    for case,row in zip(cases,msg['rows']):
        try:
            if 'error' in row:raise ValueError(row['error'])
            out.append({'cost':evaluation.replay_cost(case,row['actions'])})
        except (ValueError,TypeError,KeyError,OverflowError) as e:
            out.append({'error':str(e)[:220]})
    return out

def scored(source,split,family):
    idx=FAMILIES.index(family)
    cases=CASES[split][idx::3]
    key=digest([source,split,family,cases])
    p=ROOT/'scores'/(key+'.json')
    with _lock_file(ROOT/'locks'/('score-'+key)):
        if p.exists():return json.loads(p.read_text())
        raw=execute(source,cases) if source.strip() else [{'error':'empty code'} for _ in cases]
        scores=[100*(ref/r['cost']-1) if 'cost' in r else INVALID for r,ref in zip(raw,REFS[split][idx::3])]
        result={'scores':scores,'raw':raw}
        save(p,result);return result

def evaluate(tag,skill,mode='sequential'):
    if mode not in ('single','restart','sequential'):raise ValueError(mode)
    tag=str(tag)
    path=(ROOT/'records'/(tag+'.json')).resolve()
    path.relative_to(ROOT/'records')
    sig=digest([tag,skill,mode])
    with _lock_file(ROOT/'locks'/('evaluate-'+digest(tag))):
        if path.exists():
            record=json.loads(path.read_text())
            if record['signature']!=sig:raise ValueError('Evaluation signature changed for '+tag)
            return record
        def inner(f):
            task=evaluation.TASKS[f]+'\n'+evaluation.CONTRACT
            base=task+'\nUse the fixed skill below to write a feasible constructive heuristic. Return only compact Python code. No third-party packages or external state.\nFixed skill:\n'+skill
            trials=[]
            for i in range(1 if mode=='single' else 2):
                prompt=base
                if i and mode=='sequential':
                    prior=trials[-1]
                    feedback='Design scores vs reference (higher is better): '+str([round(v,1) for v in prior['design']])+'.'
                    if prior['error']:feedback+=' Evaluator returned: '+prior['error']
                    prompt+='\nPrior program:\n'+prior['source']+'\n'+feedback+'\nUse this feedback to make a substantive improvement consistent with the fixed skill.'
                source=llm(f'{tag}/inner/{f}/{i+1}',prompt,system='Write a deterministic compact Python heuristic.')
                design=scored(source,'design',f)
                trials.append(dict(source=source,design=design['scores'],error=next((r['error'] for r in design['raw'] if 'error'in r),''),
                                   iteration=i+1))
            best=max(trials,key=lambda t:(-sum(v==INVALID for v in t['design']),statistics.mean(t['design'])))
            source=best['source'] if any(v>INVALID for v in best['design']) else ''
            return f,dict(source=source,trials=trials,design=best['design'],selected=best['iteration'],selection=scored(source,'selection',f)['scores'])
        with ThreadPoolExecutor(3) as ex:by_family=dict(ex.map(inner,FAMILIES))
        result=dict(tag=tag,skill=skill,mode=mode,signature=sig,sources={f:d['source'] for f,d in by_family.items()},
                    trials={f:d['trials'] for f,d in by_family.items()},selected={f:d['selected'] for f,d in by_family.items()})
        for split in ('design','selection'):
            result[split]=[by_family[f][split][i] for i in range(COUNTS[split]) for f in FAMILIES]
        path.parent.mkdir(parents=True,exist_ok=True)
        save(path,result);return result

if __name__=='__main__':
    for i,f in enumerate(FAMILIES):
        fn=evaluation.REFERENCES[f]
        source=inspect.getsource(fn).replace('def '+fn.__name__+'(', 'def '+evaluation.ENTRY[f]+'(')
        result=scored(source,'design',f)
        assert all(abs(n)<1e-7 for n in result['scores']),result
    print('Reference heuristics reproduce zero on all 84 design instances.')
