"""Checkpointed coordinator for the agreed paired Skill-S/AlgoEvo experiment."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
from threading import Event, Thread
import hashlib
import json
import os
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'real_run'))
from backend import MODEL, now
from run import host_monitor
sys.path.insert(0,str(HERE))
import cityu, shared, skill_search
from skill_s.experiment import save, locked_run
ROOT=Path(__file__).resolve().parents[2] / 'runs/smoke-compare'
METHODS=('Skill-S','AlgoEvo')
REPEAT_SEEDS=(202612051,202612052,202612053)

def read(path):
    return json.loads(path.read_text())

def immutable(path,value):
    if path.exists():
        if read(path)!=value:
            raise RuntimeError(f'Fixed experimental setting changed at {path}')
    else: save(path,value)

def phase(root, name):
    print(f'{now()} {root.name}: {name}',flush=True)
    with (ROOT/'milestones.jsonl').open('a') as f:
        f.write(json.dumps({'at':now(),'repeat':root.name,'step':name})+'\n')

def wait_native(gateway):
    ready=HERE/'native-ready.json'
    while not ready.exists():
        if gateway.halt.wait(1):
            raise RuntimeError('Comparison stopped before native arm started.')
    import native_backend
    return native_backend

def report_data(rows):
    notes=['AlgoEvo uses the original local agent and its learning tools with a shared safe evaluator. New-code diagnostic probes must use a charged submission. Previously scored code can be inspected without buying another evaluation.',
           'AlgoEvo has access to its fixed source baseline during native training. Counts of baseline executions and charged model-authored trials are recorded separately.',
           'Packing readout explicitly makes the two frozen routing documents in the same AlgoEvo history available to its agent. Both methods receive the same packing interface and practice cases after freezing.',
           'A best-of-ten score assumes the evaluator can try all ten slots on the test instance. It measures available coverage, not performance of a selector that must choose a slot before evaluation.']
    return {'runs':rows,'metadata':{'limitations':notes,'model':MODEL,'token_caps':cityu.LIMITS}}

def main():
    with locked_run(ROOT):
        try: os.nice(10)
        except OSError: pass
        stop=Event()
        Thread(target=host_monitor,args=(ROOT,stop),daemon=True).start()
        data,refs,order=shared.make_data(ROOT)
        assert len(order)==320
        source={stage:data[stage] for stage in ('design','selection')}
        src_refs={stage:refs[stage] for stage in source}
        spec={'model':MODEL,'repeat_seeds':list(REPEAT_SEEDS),'data_seed':20261205,
              'population':10,'outer_rounds_after_init':3,'inner_drafts_including_initial':3,
              'independent_inner_designs':3,'native_training_attempts_per_history_per_family':36,
              'native_source_episodes_per_family':3,'native_histories':10,
              'training_case_caps':{'design_per_candidate':16,'selection_per_incumbent':32,
                 'skill_s_source_candidate_instance_opportunities':11520,
                 'skill_s_source_selection_opportunities':7680,
                 'both_source_scored_candidate_cap':720},
              'freeze_before_packing':True,'shared_case_order':True,'max_network_calls':4,
              'max_parallel_wasi_evaluators':1,'token_ceiling_per_arm_per_repeat':cityu.LIMITS,
              'per_response_token_max':cityu.OUTPUT_LIMIT,'all_cases':320}
        immutable(ROOT/'protocol.json',spec)
        gateway=cityu.Gateway(ROOT)
        rows=[]
        try:
            for i,seed in enumerate(REPEAT_SEEDS,1):
                name=f'repeat-{i}'; r=ROOT/name; r.mkdir(exist_ok=True)
                if (r/'paired-results.json').exists():
                    rows.append(read(r/'paired-results.json'));continue
                def client(method,stage):return cityu.Client(gateway,name,method,stage)
                def native_phase(stage):
                    engine=wait_native(gateway)
                    folder=r/'native';folder.mkdir(exist_ok=True)
                    if stage=='train':
                        fn=engine.train_history; args=(source,src_refs)
                    else:
                        fn=engine.design_history; args=(data['practice'],refs['practice'])
                    c=client('AlgoEvo',stage)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        jobs={str(j):pool.submit(fn,folder,j,c,*args,seed+997*j) for j in range(10)}
                        result={j:v.result() for j,v in jobs.items()}
                    return result
                def guard(fn,*args,**kwargs):
                    try:return fn(*args,**kwargs)
                    except BaseException:
                        print(traceback.format_exc(),flush=True)
                        gateway.halt.set()
                        raise
                phase(r,'source training')
                with ThreadPoolExecutor(max_workers=2) as arms:
                    n=arms.submit(guard,native_phase,'train')
                    s=arms.submit(guard,skill_search.train,r/'skills',client('Skill-S','train'),source,src_refs,seed,workers=4)
                    s.result();n.result()
                phase(r,'both methods frozen; fresh heuristic design')
                with ThreadPoolExecutor(max_workers=2) as arms:
                    n=arms.submit(guard,native_phase,'readout')
                    s=arms.submit(guard,skill_search.design_frozen,r/'skills',client('Skill-S','readout'),
                                  data['practice'],refs['practice'],workers=4)
                    sources={'Skill-S':s.result(),'AlgoEvo':n.result()}
                phase(r,'all heuristic programs frozen; paired held-out scoring')
                outcomes={}
                for m in METHODS:
                    outcomes[m]=shared.score_portfolio(r/('test-skills' if m=='Skill-S' else 'test-native'),
                                                        sources[m], data['test'],refs['test'],workers=1)
                usage={}
                for m in METHODS:
                    u=Counter()
                    for st in ('train','readout'):
                        u.update(gateway.stats.get('/'.join([name,m,st]),{}))
                    if m=='Skill-S':
                        u['candidate_evaluations']=sum(1 for p in (r/'skills').rglob('turn-*-score.json'))
                    else:
                        observed=Counter()
                        for path in (r/'native').rglob('trials/*.json'):
                            trial=read(path);observed[trial['kind']]+=1
                        u['candidate_evaluations']=observed['candidate']+observed['rejected']
                        u['probes']=observed['probe']; u['baselines']=observed['baseline']
                    usage[m]=dict(u)
                row={'id':name,'methods':outcomes,'usage':usage}
                save(r/'paired-results.json',row);rows.append(row)
                save(ROOT/'report_input.json',report_data(rows))
                phase(r,'paired results complete')
            save(ROOT/'report_input.json',report_data(rows))
            phase(ROOT,'all three paired repetitions complete')
        finally: stop.set()

if __name__=='__main__': main()
