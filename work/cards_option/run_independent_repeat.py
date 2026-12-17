"""Run an outstanding registered repeat while another independent seed is blocked."""
import argparse
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

PROJECT = Path(__file__).resolve().parents[2]
RUNS = PROJECT/'runs'
ROOT = RUNS/'smoke-compare-cards'
ORIGINAL = PROJECT/'experiments/compare_cards.py'
specification = importlib.util.spec_from_file_location('registered_comparison', ORIGINAL)
coordinator = importlib.util.module_from_spec(specification)
specification.loader.exec_module(coordinator)
sys.dont_write_bytecode = True
sys.path.insert(0, str(PROJECT/'src'))
from skill_s import experience_cards, matched_search
from skill_s.experiment import locked_run, save

def run(rid):
    args = SimpleNamespace(project=PROJECT, baseline=RUNS/'smoke-compare', skillopt=RUNS/'skillopt-compare',
                           output=ROOT, runtime=None, experience_cards=True)
    spec = coordinator.verified_protocol(args)
    coordinator.validate_output(args, spec)
    runtime = coordinator.locate_runtime(args)
    sys.path[:0] = [str(runtime/'smoke_compare'), str(runtime/'real_run')]
    import cityu, shared
    from backend import now
    archived = spec['archived_protocol']
    if (cityu.MODEL,cityu.LIMITS,cityu.OUTPUT_LIMIT) != (archived['model'],archived['token_ceiling_per_arm_per_repeat'],archived['per_response_token_max']):
        raise ValueError('Changed model or budget')
    checks = {'coordinator':ORIGINAL,'matched_search':Path(matched_search.__file__),
              'evaluator':Path(shared.__file__),'gateway':Path(cityu.__file__),
              'experience_cards':Path(experience_cards.__file__)}
    if {k:coordinator.file_hash(v) for k,v in checks.items()} != coordinator.read(ROOT/'implementation.json'):
        raise ValueError('Registered implementation changed')
    seed = dict(zip(coordinator.REPEATS,archived['repeat_seeds'],strict=True))[rid]
    def mark(step):
        row = dict(at=now(), repeat=rid, step=step)
        print(json.dumps(row),flush=True)
        with (ROOT/'milestones.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
    try: os.nice(10)
    except OSError: pass
    with locked_run(ROOT):
        r=ROOT/rid
        r.mkdir(exist_ok=True)
        if (r/'complete.json').exists(): return
        config={'repeat':rid,'seed':seed,'driver_sha256':coordinator.file_hash(Path(__file__)),
                'registered_coordinator_sha256':coordinator.file_hash(ORIGINAL)}
        entry=r/'independent-dispatch.json'
        if entry.exists() and coordinator.read(entry)!=config: raise ValueError('Dispatch changed')
        if not entry.exists(): save(entry,config)
        shared.configure_worker(ROOT)
        gateway=cityu.Gateway(ROOT)
        train=cityu.Client(gateway,rid,spec['method'],'train')
        readout=cityu.Client(gateway,rid,spec['method'],'readout')
        reused=spec['reused_initial_usage'][rid]
        gateway.spent[train.arm] += reused['input_tokens']+reused['output_tokens']
        manifest = coordinator.read(args.baseline/'data-manifest.json')
        data,refs = manifest['instances'],manifest['reference_objectives']
        source={s:{f:data[s][f] for f in coordinator.FAMILIES} for s in ('design','selection')}
        reference={s:{f:refs[s][f] for f in coordinator.FAMILIES} for s in source}
        mark('source training from shared generation zero; independently dispatched')
        slots=matched_search.train(r/'skills',train,source,reference,seed,workers=4,execute=shared.worker,
                                   experience_cards=True,initial_members=args.baseline/rid/'skills/members')
        coordinator.validate_freeze(r,args.baseline,slots)
        mark('source skills frozen; fresh independent designs')
        sources=matched_search.design_frozen(r/'skills',readout,data['practice'],refs['practice'],workers=4,execute=shared.worker)
        if sources!=coordinator.read(r/'skills/fresh-sources.json'):raise ValueError('Program freeze mismatch')
        mark('all programs frozen; score held-out cases')
        shared.score_portfolio(r/'test',sources,data['test'],refs['test'],workers=1)
        drafts=sum(1 for g in range(1,4) for _ in (r/'skills/members').glob(f'g{g:03d}-s*/**/turn-*-score.json'))
        fresh=sum(1 for _ in (r/'skills/fresh-designs').rglob('turn-*-score.json'))
        if (drafts,fresh)!=(540,270): raise ValueError('Draft budget mismatch')
        actual=dict(gateway.stats[train.arm])
        effective=Counter(actual)
        effective.update({k:reused[k] for k in ('calls','input_tokens','output_tokens')})
        save(r/'complete.json',dict(id=rid, method=spec['method'], actual_training_drafts=drafts,
             reused_training_drafts=180,training_drafts=180+drafts,readout_drafts=fresh,
             actual_train_usage=actual,actual_readout_usage=dict(gateway.stats[readout.arm]),
             effective_train_usage=dict(effective),reused_initial_usage=reused))
        mark('held-out scoring complete')
        if all((ROOT/rep/'complete.json').is_file() for rep in coordinator.REPEATS): coordinator.compare(args,spec,ROOT)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('repeat',choices=coordinator.REPEATS)
    run(parser.parse_args().repeat)
