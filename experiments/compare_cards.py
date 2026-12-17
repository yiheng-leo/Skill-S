"""Paired Skill-S ablation using the recorded smoke-compare data, evaluator and initial population."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys


MANIFEST_HASH = '864ce85da7118c0e31b55c1ae49365c31371d46df7085fa15c231f7bb7869613'
FAMILIES = ('tsp', 'cvrp')
REPEATS = ('repeat-1', 'repeat-2', 'repeat-3')
HERE = Path(__file__).resolve()


def read(path):
    return json.loads(path.read_bytes())


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def project_default():
    for directory in HERE.parents:
        if (directory/'src/skill_s/agent.py').is_file():
            return directory
    return Path.home()/'Documents/Research/Skill-S/skill-s'


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--run', action='store_true', help='Run the new arm using the CityU model.')
    mode.add_argument('--plan', action='store_true', help='Check the archive without creating files or calling the model (default).')
    parser.add_argument('--experience-cards', action='store_true', help='Include six training-search cards per parent in CS/LS.')
    parser.add_argument('--project', type=Path, default=project_default())
    parser.add_argument('--baseline', type=Path, help='Completed smoke-compare archive; defaults to PROJECT/runs/smoke-compare.')
    parser.add_argument('--skillopt', type=Path, help='Completed skillopt-compare archive next to the baseline.')
    parser.add_argument('--output', type=Path, help='Separate output directory; each setting has its own default.')
    parser.add_argument('--runtime', type=Path, help='Matched experiment runtime (directory containing smoke_compare and real_run).')
    args = parser.parse_args()
    args.project = args.project.resolve()
    args.baseline = (args.baseline or args.project/'runs/smoke-compare').resolve()
    if args.skillopt:
        args.skillopt = args.skillopt.resolve()
    else:
        sibling = args.baseline.parent/'skillopt-compare'
        args.skillopt = sibling if sibling.exists() else None
    suffix = 'cards' if args.experience_cards else 'no-cards-replay'
    args.output = (args.output or args.baseline.parent/f'smoke-compare-{suffix}').resolve()
    for archive in (args.baseline, args.skillopt):
        if archive is None: continue
        if args.output.is_relative_to(archive) or archive.is_relative_to(args.output):
            parser.error('Output must be separate from both original archives.')
    return args


def reused_calls(baseline):
    result = {rid:Counter() for rid in REPEATS}
    proposal_file = r'proposal(?:-retry-[1-4])?\.json'
    design_file = r'(?:tsp|cvrp)/replica-[0-2]/turn-0[1-3]-response\.json'
    for line in (baseline/'usage.jsonl').read_text().splitlines():
        row = json.loads(line)
        rid, method, stage = row['arm'].split('/')
        if method != 'Skill-S' or stage != 'train':
            continue
        prefix = f'{rid}/skills/members/'
        if re.fullmatch(prefix+r'g000-s00[0-9]/(?:'+proposal_file+'|'+design_file+')', row['path']):
            key = {'heuristic':'draft_calls','skill':'proposal_calls'}[row['kind']]
            result[rid].update({key:1,'calls':1,'input_tokens':row['input_tokens'],'output_tokens':row['output_tokens']})
    for rid, stats in result.items():
        if stats['draft_calls'] != 180 or stats['proposal_calls'] < 10:
            raise ValueError(f'Archived initial population usage is incomplete at {rid}.')
    return {r:dict(counts) for r,counts in result.items()}


def archived_budgets(baseline, opt):
    """Count real provider usage by arm and keep the actually scored candidate counts."""
    usage = {rid:{} for rid in REPEATS}
    sources = [baseline] if opt is None else [baseline, opt]
    for source in sources:
        with (source/'usage.jsonl').open() as ledger:
            for line in ledger:
                row = json.loads(line)
                rid, method, stage = row['arm'].split('/')
                by_stage = usage[rid].setdefault(method, {})
                counts = by_stage.setdefault(stage, Counter())
                counts.update(calls=1, input_tokens=row['input_tokens'], output_tokens=row['output_tokens'])
    evidence = read(baseline/'reports/smoke-compare-resources.json')['recorded_work']
    for rid in REPEATS:
        for method in ('Skill-S', 'AlgoEvo'):
            for stage in ('train', 'readout'):
                usage[rid][method][stage]['scored_drafts'] = evidence[rid][method][stage]['attempts']
        if opt:
            done = read(opt/rid/'complete.json')
            for stage, count_key in [('train','training_drafts'), ('readout','readout_drafts')]:
                counts = usage[rid]['SkillOpt'][stage]
                if counts['calls'] != done[stage+'_calls']: raise ValueError(f'SkillOpt usage mismatch for {rid}/{stage}.')
                counts['scored_drafts'] = done[count_key]
    totals = {}
    for methods in usage.values():
        for method, stages in methods.items():
            phases = totals.setdefault(method, {})
            for stage, counts in stages.items():
                phases.setdefault(stage, Counter()).update(counts)
    return {'by_repeat':usage, 'totals':totals}


def verified_protocol(args):
    from skill_s.matched_search import initial_source_digest
    baseline, opt = args.baseline, args.skillopt
    old = read(baseline/'protocol.json')
    opt_spec = read(opt/'protocol.json') if opt else None
    manifest_hash = file_hash(baseline/'data-manifest.json')
    if manifest_hash != MANIFEST_HASH or (opt_spec and opt_spec['data_manifest_sha256'] != manifest_hash):
        raise ValueError('The archived benchmarks or references differ.')
    required = {'population':10, 'outer_rounds_after_init':3, 'inner_drafts_including_initial':3,
                'independent_inner_designs':3,'max_network_calls':4,'max_parallel_wasi_evaluators':1,
                'all_cases':320,'repeat_seeds':[202612051,202612052,202612053]}
    if any(old[k] != v for k,v in required.items()):
        raise ValueError('The previous protocol differs from the supported experiment.')
    for k in ('model','repeat_seeds','data_seed'):
        if opt_spec and opt_spec[k] != old[k]: raise ValueError(f'Different archived SkillOpt setting: {k}')
    hashes = {}
    for rid in REPEATS:
        paired_hash = file_hash(baseline/rid/'paired-results.json')
        hashes[rid] = {'initial_source_data':initial_source_digest(baseline/rid/'skills/members'),
                       'paired_results':paired_hash}
        if opt_spec:
            if paired_hash != opt_spec['archived_results_sha256'][rid]:
                raise ValueError(f'Changed original outcomes for {rid}.')
            if read(opt/rid/'complete.json')['id'] != rid:
                raise ValueError(f'Incomplete SkillOpt result for {rid}.')
            hashes[rid]['skillopt_test'] = file_hash(opt/rid/'test/test-scores.json')
    method = 'Skill-S + cards' if args.experience_cards else 'Skill-S replay'
    return {'study':'paired-skill-s-experience-cards-v1','method':method,'experience_cards':args.experience_cards,
            'cards_per_source_skill':6 if args.experience_cards else 0,
            'source_model_calls_for_cards':0, 'archived_protocol':old,'data_manifest_sha256':manifest_hash,
            'archive_hashes':hashes, 'reused_initial_usage':reused_calls(baseline),
            'archived_actual_budgets':archived_budgets(baseline,opt),
            'drafts_per_repeat':{'reused_initial_training':180, 'new_training':540,
                                 'effective_training':720,'new_readout':270},
            'scoring':'Average the 3 fresh implementations per slot and case, take best of ten, then compute the equal-weight three-family mean.'}


def validate_output(args, spec):
    out = args.output
    if out.exists() and not out.is_dir(): raise ValueError(f'Output is not a directory: {out}')
    if (out/'protocol.json').exists():
        if read(out/'protocol.json') != spec:
            raise ValueError(f'Output contains a different experiment: {out}')
    elif out.exists() and any(p.name != '.lock' for p in out.iterdir()):
        raise ValueError(f'Choose an empty output directory: {out}')


def locate_runtime(args):
    if args.runtime:
        root = args.runtime.resolve()
        if root.name == 'smoke_compare': root = root.parent
    else:
        original = Path(read(args.baseline/'provenance.json')['driver'])
        root = original.parent.parent
    for file in ('smoke_compare/cityu.py','smoke_compare/shared.py','smoke_compare/report_scores.py',
                 'real_run/backend.py','wasmtools/runner.mjs','wasmtools/python312.wasm'):
        if not (root/file).is_file(): raise ValueError(f'Missing {file} under {root}. Supply --runtime with the matched runtime directory.')
    return root


def compare(args, spec, new):
    """Score archived arms and the newly frozen portfolios with the very same reporter."""
    from report_scores import GROUPS, mean, portfolio, run_stats
    from skill_s.experiment import save
    methods = ['Skill-S', 'AlgoEvo']
    if args.skillopt: methods.append('SkillOpt')
    methods.append(spec['method'])
    per_run, profiles = {},{}
    for rid in REPEATS:
        prior = read(args.baseline/rid/'paired-results.json')['methods']
        raw = {**prior, spec['method']:read(new/rid/'test/test-scores.json')['gaps']}
        if args.skillopt:
            raw['SkillOpt'] = read(args.skillopt/rid/'test/test-scores.json')['gaps']
        profiles[rid], per_run[rid] = {},{}
        for m in methods:
            groups = {g:portfolio(raw[m][g])[0] for g in GROUPS}
            profiles[rid][m] = groups
            per_run[rid][m] = run_stats(groups)
    combined = {m:{g:[mean(values) for values in zip(*(profiles[r][m][g] for r in REPEATS),strict=True)]
                   for g in GROUPS} for m in methods}
    resources = {r:read(new/r/'complete.json') for r in REPEATS}
    save(new/'comparison.json', {'methods':methods,'run_ids':REPEATS,'per_run':per_run,
                                 'cases':combined,'aggregate':{m:run_stats(combined[m]) for m in methods},
                                 'resources_new_arm':resources,'archived_actual_budgets':spec['archived_actual_budgets'],
                                 'data_manifest_sha256':spec['data_manifest_sha256']})


def validate_freeze(r, baseline, slots):
    if len(slots) != 10 or len({s['id'] for s in slots}) != 10:
        raise ValueError(f'Invalid frozen skill set at {r}.')
    # Check the starting scores/identities were paired exactly; cards affect later proposals only.
    if read(r/'skills/generation-0.json') != read(baseline/r.name/'skills/generation-0.json'):
        raise ValueError(f'Generation-zero survivor order or coverage changed at {r}.')
    for i in range(10):
        rel = Path('skills/members')/f'g000-s{i:03d}'/'member.json'
        before, after = read(baseline/r.name/rel), read(r/rel)
        if any(before[k] != after[k] for k in ('skill','operator','parents','selection_gaps')):
            raise ValueError(f'Generation-zero skill or scores changed at {rel}.')


def run(args, spec, runtime):
    # Import the chosen package before the archived runtime adds its original paths.
    sys.path.insert(0,str(args.project/'src'))
    from skill_s import matched_search
    from skill_s.experiment import locked_run, save
    sys.path[:0] = [str(runtime/'smoke_compare'),str(runtime/'real_run')]
    import cityu
    import shared
    from backend import now

    registered = spec['archived_protocol']
    if cityu.MODEL != registered['model'] or cityu.LIMITS != registered['token_ceiling_per_arm_per_repeat'] or cityu.OUTPUT_LIMIT != registered['per_response_token_max']:
        raise ValueError('Loaded gateway model or token ceilings differ from the archived protocol.')
    root = args.output
    try: os.nice(10)
    except OSError: pass
    with locked_run(root):
        validate_output(args,spec)
        if not (root/'protocol.json').exists(): save(root/'protocol.json',spec)
        implementation = {'coordinator':file_hash(HERE),'matched_search':file_hash(Path(matched_search.__file__)),
                          'evaluator':file_hash(runtime/'smoke_compare/shared.py'),'gateway':file_hash(runtime/'smoke_compare/cityu.py')}
        if args.experience_cards:
            from skill_s import experience_cards
            implementation['experience_cards']=file_hash(Path(experience_cards.__file__))
        state = root/'implementation.json'
        if state.exists() and read(state) != implementation: raise ValueError('Implementation differs from the registered run.')
        if not state.exists(): save(state,implementation)
        manifest = read(args.baseline/'data-manifest.json')
        data,refs = manifest['instances'],manifest['reference_objectives']
        training = {stage:{f:data[stage][f] for f in FAMILIES} for stage in ('design','selection')}
        targets = {stage:{f:refs[stage][f] for f in FAMILIES} for stage in training}
        shared.configure_worker(root)
        gateway = None
        def mark(rid, step):
            event={'at':now(),'repeat':rid,'step':step}
            print(json.dumps(event),flush=True)
            with (root/'milestones.jsonl').open('a') as stream: stream.write(json.dumps(event)+'\n')

        for rid,seed in zip(REPEATS,registered['repeat_seeds'],strict=True):
            r=root/rid
            if (r/'complete.json').exists(): continue
            r.mkdir(exist_ok=True)
            if gateway is None: gateway=cityu.Gateway(root)
            client=cityu.Client(gateway,rid,spec['method'],'train')
            readout=cityu.Client(gateway,rid,spec['method'],'readout')
            reused=spec['reused_initial_usage'][rid]
            # The fresh ledger charges actual requests. The effective experimental
            # ceiling includes the original G0 input/output tokens on every restart.
            gateway.spent[client.arm] += reused['input_tokens']+reused['output_tokens']
            mark(rid,'source training from shared generation zero')
            slots=matched_search.train(r/'skills',client,training,targets,seed,workers=4,execute=shared.worker,
                                       experience_cards=args.experience_cards,
                                       initial_members=args.baseline/rid/'skills/members')
            validate_freeze(r,args.baseline,slots)
            mark(rid,'source skills frozen; fresh independent designs')
            sources=matched_search.design_frozen(r/'skills',readout,data['practice'],refs['practice'],
                                                workers=4,execute=shared.worker)
            if sources != read(r/'skills/fresh-sources.json'): raise ValueError('Fresh source freeze mismatch.')
            mark(rid,'all programs frozen; score held-out cases')
            shared.score_portfolio(r/'test',sources,data['test'],refs['test'],workers=1)
            # Distinguish fresh paid computation from the 180 shared G0 drafts.
            train_drafts=sum(1 for g in range(1,4) for _ in (r/'skills/members').glob(f'g{g:03d}-s*/**/turn-*-score.json'))
            test_drafts=sum(1 for _ in (r/'skills/fresh-designs').rglob('turn-*-score.json'))
            if (train_drafts,test_drafts) != (540,270): raise ValueError(f'Draft budget mismatch in {rid}.')
            actual_train=dict(gateway.stats[client.arm]); actual_readout=dict(gateway.stats[readout.arm])
            effective=Counter(actual_train)
            effective.update({k:reused[k] for k in ('calls','input_tokens','output_tokens')})
            save(r/'complete.json',dict(id=rid,method=spec['method'],actual_training_drafts=train_drafts,
                 reused_training_drafts=180,training_drafts=train_drafts+180,readout_drafts=test_drafts,
                 actual_train_usage=actual_train,actual_readout_usage=actual_readout,
                 effective_train_usage=dict(effective),reused_initial_usage=reused))
            mark(rid,'held-out scoring complete')
        compare(args,spec,root)
        mark(root.name,'all three paired comparisons complete')


def main():
    args = arguments()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.project/'src'))
    spec = verified_protocol(args)
    runtime = locate_runtime(args)
    validate_output(args,spec)
    if args.run:
        run(args,spec,runtime)
    else:
        print(json.dumps({'method':spec['method'],'output':str(args.output),'runtime':str(runtime),
                          'data_manifest_sha256':spec['data_manifest_sha256'],'repeat_seeds':spec['archived_protocol']['repeat_seeds'],
                          'drafts_per_repeat':spec['drafts_per_repeat'],'reused_initial_usage':spec['reused_initial_usage'],
                          'archived_actual_totals':spec['archived_actual_budgets']['totals'],
                          'token_ceiling_per_arm_per_repeat':spec['archived_protocol']['token_ceiling_per_arm_per_repeat'],
                          'verified':True,'provider_calls_made':0},indent=2))

if __name__=='__main__': main()
