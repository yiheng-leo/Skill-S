"""Run only the new SkillOpt arm against the immutable smoke-compare data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Event, Thread

for var in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[var] = '1'
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'smoke_compare'), str(HERE.parent/'real_run')]
import cityu
import shared
import skill_search
from backend import MODEL, now
from run import host_monitor
from skill_s.experiment import locked_run, save

PROJECT = Path(__file__).resolve().parents[2]
OLD = PROJECT/'runs/smoke-compare'
NEW = PROJECT/'runs/skillopt-compare'
EXPECTED_DATA = '864ce85da7118c0e31b55c1ae49365c31371d46df7085fa15c231f7bb7869613'
NATIVE_COMMIT = '1729976294d07511131d391063da5fce22353d60'
FAMILIES = ('tsp', 'cvrp')

def read(p):
    return json.loads(p.read_text())

def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def fixed(path, value):
    if path.exists():
        if read(path) != value:
            raise ValueError(f'Immutable inputs have changed at {path}')
    else:
        save(path, value)

def mark(r, step):
    row = dict(at=now(), repeat=r.name, step=step)
    print(json.dumps(row), flush=True)
    with (NEW/'milestones.jsonl').open('a') as fp:
        fp.write(json.dumps(row)+'\n')

def prepare(mode):
    manifest = OLD/'data-manifest.json'
    previous = read(OLD/'protocol.json')
    upstream = PROJECT/'references/SkillOpt'
    rev = subprocess.check_output(['git', '-C', str(upstream), 'rev-parse', 'HEAD'],text=True).strip()
    if sha(manifest) != EXPECTED_DATA or rev != NATIVE_COMMIT or MODEL != previous['model']:
        raise ValueError('Archived data, model, or upstream SkillOpt version changed.')
    if subprocess.check_output(['git','-C',str(upstream),'diff','HEAD','--','skillopt'],text=True):
        raise ValueError('Upstream SkillOpt implementation differs from the pinned commit.')
    previous_runs = {f'repeat-{i}':sha(OLD/f'repeat-{i}'/'paired-results.json') for i in range(1,4)}
    spec = dict(mode=mode, model=MODEL, data_seed=previous['data_seed'],
                repeat_seeds=previous['repeat_seeds'], data_manifest_sha256=EXPECTED_DATA,
                archived_results_sha256=previous_runs, upstream_commit=rev,
                starter='Original Skill-S generation-zero text from the same slot and repetition; specialist runs use its single-family subsection.',
                source_families=list(FAMILIES), slots=10, source_design_cases_per_family=16,
                source_selection_cases_per_family=32, practice_per_family=16, test_cases=320,
                native_updates=3, training_rollouts_per_family_by_update=[2,3,3],
                validation_rollouts_per_family_per_distinct_skill=1, drafts_per_rollout=3,
                max_training_drafts_per_repetition=720, frozen_readout_drafts_per_repetition=270,
                readout_replicas_per_slot_per_family=3, token_caps=cityu.LIMITS,
                readout='Mean of three designs per slot on each test instance, then best of ten. For paired specialists only the matching document is used for routing. Both frozen same-slot documents are available in packing.',
                training_metric='Native gate uses validation mean of 1 - cost/(101 * instance reference); invalid design scores zero.',
                cpu_evaluators=1, max_concurrent_model_calls=4)
    fixed(NEW/'protocol.json',spec)
    return spec, read(manifest)

def starter_for(rid, i, family=None):
    name=f'g000-s{i:03d}'
    item=read(OLD/rid/'skills'/'members'/name/'member.json')
    if item['id']!=name or item['operator']!='init' or item['parents']:
        raise ValueError('Expected the original unevolved starter.')
    text=item['skill']
    if family:
        pattern=r'^## '+family.upper()+r'\s*\n(.+?)(?=^## |\Z)'
        match=re.search(pattern,text,re.M|re.S)
        if not match: raise ValueError(f'Missing {family} in {name}')
        text='## '+family.upper()+'\n'+match[1].strip()
    return text

def source_slice(data, families):
    return {stage:{f:data[stage][f] for f in families} for stage in ('design','selection')}

def train(r, client, data, refs, seed, mode):
    if (r/'freeze.json').is_file():
        return read(r/'freeze.json')
    from native_train import train_document
    groups=[('mixed',FAMILIES)] if mode=='mixed' else [(f,(f,)) for f in FAMILIES]
    slots=[]
    for i in range(10):
        slot=f'slot-{i+1:02d}'
        docs={}
        for j,(key,families) in enumerate(groups):
            start=starter_for(r.name,i,None if mode=='mixed' else key)
            directory=r/'train'/slot/key
            docs[key]=train_document(directory,client,source_slice(data,families),source_slice(refs,families),
                                     families,seed+997*i+17*j,start)
            if not isinstance(docs[key],str) or not docs[key].strip():
                raise ValueError(f'Missing native best skill at {directory}')
        slots.append(dict(id=slot,documents=docs))
        mark(r,slot+' skill training complete')
    result=dict(mode=mode,slots=slots)
    fixed(r/'freeze.json',result)
    return result

def readout(r, client, frozen, cases, refs):
    src={}
    for slot in frozen['slots']:
        docs=slot['documents']
        prompts={f:docs['mixed'] for f in cases} if frozen['mode']=='mixed' else {
            'tsp':docs['tsp'], 'cvrp':docs['cvrp'],
            'bp':'Frozen TSP skill:\n'+docs['tsp']+'\n\nFrozen CVRP skill:\n'+docs['cvrp']}
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs={(f,j):pool.submit(skill_search._design,r/'readout'/slot['id']/f/f'replica-{j}',
                                  prompts[f], f, cases[f], refs[f],None,None,client,shared.worker)
                  for f in cases for j in range(3)}
            try:
                src[slot['id']]={f:[jobs[f,j].result()['source'] for j in range(3)] for f in cases}
            except BaseException:
                client.gateway.halt.set()
                for job in jobs.values(): job.cancel()
                raise
    fixed(r/'frozen-programs.json',src)
    return src

def count_trials(path):
    return sum(1 for _ in path.rglob('turn-*-score.json'))

def run(mode, prepare_only):
    NEW.mkdir(exist_ok=True)
    with locked_run(NEW):
        spec, manifest=prepare(mode)
        if prepare_only: return
        shared.configure_worker(NEW)
        try:
            os.nice(10)
        except PermissionError:
            pass
        stop=Event()
        Thread(target=host_monitor,args=(NEW,stop),daemon=True).start()
        try:
            gateway=cityu.Gateway(NEW)
            data,refs=manifest['instances'],manifest['reference_objectives']
            for i,seed in enumerate(spec['repeat_seeds'],1):
                r=NEW/f'repeat-{i}'
                r.mkdir(exist_ok=True)
                if (r/'complete.json').is_file(): continue
                train_client=cityu.Client(gateway,r.name,'SkillOpt','train')
                test_client=cityu.Client(gateway,r.name,'SkillOpt','readout')
                mark(r,'native source training')
                frozen=train(r,train_client,data,refs,seed,mode)
                mark(r,'all ten slots frozen; fresh design')
                sources=readout(r,test_client,frozen,data['practice'],refs['practice'])
                mark(r,'all programs frozen; held-out scoring')
                shared.score_portfolio(r/'test',sources,data['test'],refs['test'],workers=1)
                n_train=count_trials(r/'train')
                n_read=count_trials(r/'readout')
                if not 0<n_train<=720 or n_read!=270:
                    raise ValueError(f'Draft budget mismatch: {n_train} and {n_read}')
                row=dict(id=r.name,method='SkillOpt',training_drafts=n_train,readout_drafts=n_read,
                         train_calls=gateway.stats[train_client.arm]['calls'],
                         readout_calls=gateway.stats[test_client.arm]['calls'],
                         training_skills=sum(len(s['documents']) for s in frozen['slots']))
                fixed(r/'complete.json',row)
                mark(r,'scoring complete')
            mark(NEW,'all three matched repetitions complete')
        finally: stop.set()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=('mixed','specialists'),required=True)
    parser.add_argument('--prepare',action='store_true')
    args=parser.parse_args()
    run(args.mode,args.prepare)
