"""Frozen-source transfer experiment using the original AlgoEvo engine and native tools."""
import json
import os
import shutil
import tempfile
from pathlib import Path

from native_adapter import (BASE, VENDOR, NativeClient, StaticVerifier, WasmTrials, digest)
from algoevo.agent import Agent
from algoevo.config import Budget, EvalContract, Objective, TaskConfig, Unit
from algoevo.engine import BANK_NAME, GRAPH_NAME, Engine
from algoskill.harness import build_fair_agent
from algoskill.protocol import Schedule
from skill_s.evaluation import CONTRACT, ENTRY, TASKS
from skill_s.experiment import save, score_source


FAMILIES = ('tsp', 'cvrp')
ARGUMENTS = {'tsp': '(current, depot, unvisited, distances)',
             'cvrp': '(current, depot, unvisited, capacity_left, demands, distances)',
             'bp': '(item, bins)'}
BASELINES = {f: 'def '+ENTRY[f]+args+':\n    '+(
    'return [-space for space in bins]' if f == 'bp' else
    'return min(unvisited, key=lambda node: distances[current][node])')+'\n'
    for f, args in ARGUMENTS.items()}


def _read(path):
    return json.loads(path.read_text())


def _worker(source, cases):
    from shared import worker
    return worker(source, cases)


def _seed_snapshot(directory, previous):
    """Carry a private registry, tree, and experience bank across training tasks.
    Each new task starts with its own local code, objective and reasoning chain.
    """
    state = directory / 'state'
    state.mkdir()
    skills = directory / 'skills'
    if previous:
        shutil.copytree(previous / 'skills', skills)
        for name in (BANK_NAME, GRAPH_NAME):
            if (previous / 'state' / name).exists():
                shutil.copyfile(previous / 'state' / name, state / name)
    else:
        for family in FAMILIES:
            tag = family + '-constructive'
            shutil.copytree(VENDOR / 'algoevo' / 'skills' / tag, skills / tag)
    return state, skills


def _config(family, workspace, name, budget, cases):
    signature = ENTRY[family]+ARGUMENTS[family]
    description = TASKS[family]+'\n'+CONTRACT+(
        '\nThe evaluator reports mean percentage gap against its fixed reference, lower is better. '
        'Array indexing uses ordinary Python tuples; NumPy is unavailable. '
        'The task contract here takes precedence over example APIs and figures in the skill documents.')
    return TaskConfig(problem_name=name, problem_dir=str(workspace), description=description,
        skills=[f+'-constructive' for f in (FAMILIES if family=='bp' else (family,))],
        objectives=[Objective(name='mean_gap_percent')], units=[Unit(name=ENTRY[family],
            file='heuristic.py', kind='function', role='constructive', signature=signature)],
        eval=EvalContract(mode='wasi_replay', entry='common-worker-'+digest(cases)[:12]),
        budget=Budget(max_evals=budget+1, max_samples=budget+1))


def _setup(engine, cfg, directory, request, worker, cases, refs, budget, training):
    ws = Path(cfg.problem_dir)
    trial = WasmTrials(engine.ev, cfg.units[0].name, ws/'heuristic.py', cases, refs, directory, worker)
    engine.ev = engine.ctx.ev = engine.diag.ev = trial
    engine.verifier = engine.ctx.verifier = StaticVerifier()
    schedule = Schedule(turns=10*budget+15, min_evals=budget+1, checkpoint=budget+1,
                        max_idle_turns=4, grace_turns=1, policy='free')
    scheduled = build_fair_agent(schedule, base_cls=Agent)
    a = scheduled(cfg,engine.ctx,request,skills_dir=str(directory/'skills'),
                  enable_run=False,expgraph_path=engine.graph_path,
                  experience_bank_path=engine.bank_path)
    tools = frozenset(('inspect', 'edit', 'diagnose', 'analyse_interaction',
                       'evaluate', 'retrieve', 'commit', 'terminate'))
    a.handlers = {n: a.handlers[n] for n in tools}
    a.schemas = [schema for schema in a.schemas if schema['function']['name'] in tools]
    native_match = a.matcher.match
    def match_frozen(cfg, text=''):
        return [skill for skill in native_match(cfg, text) if skill.name in cfg.skills]
    a.matcher.match = match_frozen
    a.graph = engine.graph
    engine.agent = a
    native_inspect = a.handlers['inspect']
    a.handlers['inspect'] = lambda args: (native_inspect(args)
        if args.get('rel') == 'heuristic.py' else {'ok': False, 'error': 'Only heuristic.py can be inspected.'})
    # Every submitted invalid program also uses one attempt, as on Skill-S.
    for tool in ('evaluate','commit'):
        handler = a.handlers[tool]
        def charge_failures(args, _handler=handler):
            if trial.evals_left <= 0:
                return {'ok':False,'budget_exhausted':True,'error':'All scored attempts spent.'}
            before = trial.total_evals
            result = _handler(args)
            if (trial.total_evals == before and args.get('unit') == cfg.units[0].name
                    and ('syntax error' in result.get('error','') or result.get('verify_failed'))):
                trial.reject(trial.filename.read_text(), result.get('error','invalid program'))
                engine.ctx.eval_calls += 1
                result['charged'] = True
            return result
        a.handlers[tool] = charge_failures
    # Coupling attribution is undefined for a single component.
    a.handlers['analyse_interaction'] = lambda args: {
        'ok':False,'error':'Only one component is present; interaction requires two different components.'}
    if not training:
        # In-trajectory cards remain available. No reflection, promotion or reinjection
        # from this target episode can change the saved source history or another replicate.
        engine._finalize_cards = lambda result: None
        engine._reflect = lambda result: ''
        engine._evolve_skill = lambda: {'refined':False,'reason':'frozen readout'}
    return trial


def _episode(path, family, cases, refs, budget, previous, client, seed, name,
             training, selection=None, sel_refs=None, execute=None):
    path.mkdir(parents=True, exist_ok=True)
    signature = digest([family,cases,refs,budget,seed,name,training,selection,sel_refs,
                        _read(previous/'summary.json')['signature'] if previous else None])
    result = path / 'complete' / 'summary.json'
    if result.exists():
        row = _read(result)
        if row['signature'] != signature: raise ValueError(f'Changed native stage inputs: {path}')
        return row
    execute = execute or _worker
    calls_dir = path/'provider'
    calls_dir.mkdir(exist_ok=True)
    # All partial native persistence stays in an isolated stage. Existing provider
    # replies remain cacheable by payload if a stage needs to replay after interruption.
    with tempfile.TemporaryDirectory(prefix='native-',dir=path) as tmp:
        directory = Path(tmp)/'complete'
        directory.mkdir()
        state, skills = _seed_snapshot(directory, previous)
        workspace = directory/'workspace'
        workspace.mkdir()
        (workspace/'heuristic.py').write_text(BASELINES[family])
        request = NativeClient(client, calls_dir)
        cfg = _config(family, workspace, name, budget, cases)
        engine = Engine(cfg,run_dir=str(directory/'native'),state_dir=str(state),
                        skills_dir=str(skills),enable_run=False,client=request)
        trial = _setup(engine,cfg,directory,request,execute,cases,refs,budget,training)
        prompt = (
            f'Use your activated skill and experience to design {cfg.units[0].signature} for the '
            f'given {family.upper()} contract. The only editable and inspectable file is heuristic.py. '
            f'Use edit followed by evaluate on unit {ENTRY[family]}. A fixed reference policy is '
            f'already on disk and has been measured. You have {budget} additional scored submissions '
            'including commits. Spend them testing distinct candidate designs and using the measured '
            'scores for subsequent revisions. You can send edit and evaluate in the same response. '
            'Probe queries only read cached measurements. At the budget limit terminate; the best '
            'scored proposal is retained. Use the listed task signature including positional order.')
        out = engine.run(prompt)
        if request.failure is not None: raise RuntimeError('Native provider failed') from request.failure
        if trial.failure is not None: raise RuntimeError('Native worker failed') from trial.failure
        if not out['integrity']['reportable']:
            raise RuntimeError(f'Native budget accounting failed: {out["integrity"]}')
        entries = [r for r in trial.records if r['kind'] in ('candidate','rejected')]
        agent_result = out['agent']
        turn_ceiling = engine.agent.schedule.ceiling()
        at_turn_ceiling = (agent_result['turn'] == turn_ceiling
                           and agent_result['stop_reason'] == f'turn ceiling reached ({turn_ceiling})')
        attempts = len(entries)
        if trial.total_evals != attempts + 1 or attempts > budget:
            raise RuntimeError(f'Native attempt count mismatch at {path}.')
        if attempts < budget and (training or not at_turn_ceiling):
            raise RuntimeError(f'Native trajectory ended after {attempts}/{budget} submissions at {path}.')
        # The matched readout uses only programs actually submitted by the agent.
        # The initial common reference itself is eligible only if explicitly resubmitted.
        valid = [r for r in entries if r['score'] is not None]
        best = min(valid,key=lambda r:r['score']) if valid else {}
        row = {'signature':signature,'task':name,'family':family,'seed':seed,
               'source':best.get('source'),'practice_or_design_mean_gap':best.get('score'),
               'scored_submissions':attempts,'fixed_baselines':1,
               'offered_submissions':budget,'unused_submissions':budget-attempts,
               'turns_used':agent_result['turn'],'turn_ceiling':turn_ceiling,
               'stop_reason':agent_result['stop_reason'],
               'probes':trial.tier0_count,'distinct_sources':len({r['source_sha256'] for r in entries}),
               'tree_size':out['tree_size'],'promotion':dict(out['skill_evolution']),
               'training':training,'activated_skills':[s['name'] for s in out['agent']['skills']],
               'integrity':out['integrity'],'usage':out['usage']}
        if row['promotion'].get('path'):
            row['promotion']['path']=str(Path('skills')/cfg.skills[0]/'SKILL.md')
        if selection is not None:
            row['selection_gaps'], row['selection_error'] = score_source(
                row['source'], selection, sel_refs, execute)
        save(directory/'summary.json',row)
        os.replace(directory,path/'complete')
    return row


def _history_path(directory, slot):
    if isinstance(slot,bool) or not isinstance(slot,int) or not 0<=slot<10:
        raise ValueError('History slot must be an integer in 0..9')
    return Path(directory).resolve()/f'history-{slot+1:02}'


def train_history(directory, slot, client, data, refs, seed):
    base = _history_path(directory,slot)
    previous = None
    # Each independently restarted task has its own experience tree within this
    # one history. Both task skills retain their own growing bank of evidence.
    for episode in range(1,4):
        for family in FAMILIES:
            path = base/'training'/f'episode-{episode}-{family}'
            _episode(path,family,data['design'][family],refs['design'][family],12,
                     previous,client,seed,f'{family}_construct_{episode}',True,
                     data['selection'][family],refs['selection'][family])
            previous = path/'complete'
    return str(previous)


def design_history(directory, slot, client, practice, practice_refs, seed):
    base = _history_path(directory,slot)
    previous = base/'training'/'episode-3-cvrp'/'complete'
    if not (previous/'summary.json').is_file():
        raise RuntimeError(f'Frozen native history incomplete at {previous}')
    sources = {}
    for family in practice:
        if family not in ARGUMENTS: raise ValueError(f'Unknown family {family}')
        sources[family] = []
        for replicate in range(1,4):
            path=base/'readout'/family/f'replica-{replicate}'
            row=_episode(path,family,practice[family],practice_refs[family],3,previous,client,
                         seed,f'{family}_practice',False)
            sources[family].append(row['source'])
    return sources
