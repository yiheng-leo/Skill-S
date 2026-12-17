"""Run the preregistered real-01 mixed-task search with recoverable independent evaluations."""
import argparse
import ctypes
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from random import Random
from threading import Event, Thread
import time

from backend import Backend, MODEL
from inner import evaluate_member, score_frozen
from skill_s.evaluation import reference_cost
from skill_s.experiment import datasets, locked_run, save, validate
from skill_s.outer import FAMILIES, FORMAT, Member, proposal, report, survivors, valid_skill


CONFIG = {
    'population': 10, 'generations': 3, 'inner_budget': 3, 'repeats': 3,
    'design_counts': [16]*3, 'selection_counts': [32]*3, 'test_counts': [64]*3,
    'sizes': [20,50], 'seed': 20261203, 'max_network': 4, 'worker_timeout': 60,
    'model': MODEL, 'local_evaluator': 'isolated Node-WASI, one worker',
}
DEFAULT_DIR = Path(__file__).resolve().parents[2] / 'runs/cityu-real-01'


def read(path):
    return json.loads(path.read_text())


def signature(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def immutable(path, obj):
    if path.exists():
        if read(path) != obj:
            raise ValueError(f'Inputs differ from immutable run checkpoint {path}.')
    else:
        save(path,obj)


def host_monitor(root, stop):
    lib = ctypes.CDLL('/usr/lib/libSystem.B.dylib')
    port = lib.mach_host_self()
    def ticks():
        counts = (ctypes.c_uint32 * 4)()
        n = ctypes.c_uint32(4)
        status = lib.host_statistics(port, 3, counts, ctypes.byref(n))
        if status != 0:
            raise RuntimeError(f'Mach CPU tick read failed ({status})')
        return list(counts)
    prev = ticks()
    while not stop.wait(15):
        cur = ticks()
        delta = [(b-a)%2**32 for a,b in zip(prev,cur)]
        total = sum(delta)
        if total:
            out={'at':datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 'cpu_busy_percent': round(100*(total-delta[2])/total,2),
                 'load_1min':os.getloadavg()[0]}
            with (root/'host_samples.jsonl').open('a') as fp:
                fp.write(json.dumps(out)+'\n')
        prev=cur


def proposal_text(client, directory, prompt):
    skill=client.model(prompt, directory/'proposal.json',kind='skill')
    for n in range(1,5):
        if valid_skill(skill):
            return skill
        skill=client.model(f'Reformat the following skill.\n{FORMAT}\n\n{skill}',
                           directory/f'proposal-repair-{n}.json',kind='skill')
    if not valid_skill(skill):
        raise ValueError(f'Bad skill format after four repairs in {directory.name}.')
    return skill


def build_candidate(g, i, population, cfg, data, refs, root, client, pool):
    member_id = f'g{g:03d}-s{i:03d}'
    op, parents, prompt = proposal(population, i, Random(f"{cfg['seed']}:operator:{g}:{i}"))
    directory = root/'skills'/member_id
    directory.mkdir(parents=True,exist_ok=True)
    path = directory/'member.json'
    skill = proposal_text(client,directory,prompt)
    if path.exists():
        record = read(path)
        member = Member(**record['member'])
        if (member.id,member.skill,member.operator,member.parents,record['proposal_signature']) != (
            member_id,skill,op,parents,signature(prompt)):
            raise ValueError(f'Stale member checkpoint for {member_id}')
        return member
    profile,bundles = evaluate_member(member_id,skill,cfg,data,refs,root,client,pool)
    member = Member(member_id,skill,op,parents,bundles,profile)
    save(path,{'member':asdict(member),'proposal_signature':signature(prompt)})
    print(f'Completed {member_id}, operator {op}',flush=True)
    return member


def test_freeze(root, initial, final, data, refs, history):
    directory=root/'frozen-test'
    directory.mkdir(exist_ok=True)
    final_ids=[m.id for m in final]
    initial_ids=[m.id for m in initial]
    union={m.id:m for m in [*final,*initial]}
    profiles={}
    for label, member in union.items():
        path=directory/f'{label}.json'
        sig=signature([member.heuristics, data['test'],refs['test']])
        if path.exists():
            record=read(path)
            if record['signature']!=sig:
                raise ValueError(f'Stale frozen test profile for {label}')
        else:
            mean,replicates=score_frozen(member.heuristics,data['test'],refs['test'])
            record={'id':label,'signature':sig,'test_gaps':mean,'replicate_gaps':replicates}
            save(path,record)
        for f in FAMILIES:
            if (len(record['test_gaps'][f]) != len(data['test'][f]) or
                len(record['replicate_gaps'][f]) != len(member.heuristics[f]) or
                any(len(row)!=len(data['test'][f]) for row in record['replicate_gaps'][f])):
                raise ValueError(f'Incomplete frozen test profile for {label}/{f}')
        profiles[label]=record['test_gaps']
    init_score=report({k:profiles[k] for k in initial_ids})
    final_profiles={k:profiles[k] for k in final_ids}
    final_score=report(final_profiles)
    save(root/'summary.json',{'final_ids':final_ids,'best_single_id':final_ids[0],
         'initial_ids':initial_ids,'test_gaps':final_profiles,'initial_test_mean_gap':init_score['mean_gap'],
         'initial_test_gaps':{k:profiles[k] for k in initial_ids},'initial_best_of_set':init_score,
         'final_best_of_set':final_score,'selection_history':history})
    print('Completed frozen test scores. Final best-of-set mean:',final_score['mean_gap'],flush=True)


def run(root):
    cfg=CONFIG
    validate(cfg)
    immutable(root/'config.json',cfg)
    data=datasets(cfg)
    refs={s:{f:[reference_cost(i) for i in xs] for f,xs in fams.items()} for s,fams in data.items()}
    immutable(root/'manifest.json',{
        'version':1,'config':cfg,'model':['CityU',MODEL],'instances':data,'reference_objectives':refs})
    client=Backend(root,max_network=cfg['max_network'])
    pop=[]
    history=[]
    all_history=read(root/'history.json') if (root/'history.json').exists() else []
    with ThreadPoolExecutor(max_workers=cfg['max_network']+2) as pool:
        for g in range(cfg['generations']+1):
            fresh=[build_candidate(g,i,pop,cfg,data,refs,root,client,pool) for i in range(cfg['population'])]
            pop=survivors(pop+fresh,cfg['population'])
            result=report({m.id:m.gaps for m in pop})
            checkpoint={'generation':g,'survivors':[m.id for m in pop],'mean_gap':result['mean_gap'],
                        'selection_best_of_set':result}
            if g<len(all_history) and all_history[g]!=checkpoint:
                raise ValueError(f'Changed selection history in generation {g}')
            history.append(checkpoint)
            if len(history)>len(all_history):
                save(root/'history.json',history)
            if g==0:
                initial=list(pop)
            print(f"Generation {g} selected: {checkpoint['survivors']}; gap {result['mean_gap']}",flush=True)
    test_freeze(root,initial,pop,data,refs,history)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',nargs='?',type=Path,default=DEFAULT_DIR)
    root=p.parse_args().root.resolve()
    try: os.nice(8)
    except PermissionError: pass
    with locked_run(root):
        stop=Event()
        Thread(target=host_monitor,args=(root,stop),daemon=True).start()
        try:
            for attempt in range(5):
                try:
                    run(root)
                    break
                except RuntimeError as e:
                    if ('retries exhausted' not in str(e) and 'Node-WASI process failed' not in str(e)) or attempt==4:
                        raise
                    delay=min(60,8*(attempt+1))
                    print(f'Transient service interruption: {e}. Resuming after {delay}s.',flush=True)
                    time.sleep(delay)
        finally:stop.set()


if __name__=='__main__':
    main()
