"""Independent inner designs for each outer skill, with checkpointed trial and replicate scores."""
from dataclasses import asdict
import hashlib
import json
from math import isfinite
from pathlib import Path
from statistics import fmean

from backend import worker
from skill_s.agent import InvalidCandidate, design_heuristic
from skill_s.evaluation import CONTRACT, TASKS
from skill_s.experiment import save, score_source
from skill_s.outer import FAMILIES


def _digest(data):
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(encoded).hexdigest()


def _stored(path, signature):
    if path.exists():
        record = json.loads(path.read_text())
        if record['signature'] != signature:
            raise ValueError(f'Checkpoint inputs changed at {path}')
        return record
    return None


def _gaps(source, cases, refs):
    if len(cases) != len(refs) or not cases:
        raise ValueError('Each evaluation case needs one reference objective.')
    values, error = score_source(source, cases, refs, worker)
    if any(x is not None and not isfinite(x) for x in values):
        raise ValueError('Non-finite gap returned by evaluator.')
    return values, error


def _mean_by_case(replicates):
    """A failed replicate makes that skill ineligible for that particular case."""
    return [None if any(v is None for v in column) else fmean(column)
            for column in zip(*replicates, strict=True)]


def _one_replica(path, signature, skill, family, budget, data, refs, client):
    path.mkdir(parents=True, exist_ok=True)
    final = path / 'result.json'
    existing = _stored(final, signature)
    if existing is not None:
        return existing['source'], existing['selection_gaps']

    turn = 0
    design_scores = []

    def propose(prompt):
        nonlocal turn
        turn += 1
        return client.model(prompt, path / f'turn-{turn:02d}-response.json', kind='heuristic')

    def loss(source):
        score_path = path / f'turn-{turn:02d}-score.json'
        trial_key = _digest([signature, source])
        record = _stored(score_path, trial_key)
        if record is None:
            values, error = _gaps(source, data['design'][family], refs['design'][family])
            record = {'signature': trial_key, 'gaps': values, 'error': error}
            save(score_path, record)
        design_scores.append(record['gaps'])
        if record['error'] is not None:
            raise InvalidCandidate(record['error'])
        return fmean(record['gaps'])

    run = design_heuristic(TASKS[family] + '\n' + CONTRACT, skill, budget=budget,
                           propose=propose, evaluate=loss)
    source = run.best.source if run.best else None
    selected, error = _gaps(source, data['selection'][family], refs['selection'][family])
    save(final, {
        'signature': signature,
        'source': source,
        'design_trials': [{**asdict(trial), 'gaps': scores}
                          for trial, scores in zip(run.trials, design_scores, strict=True)],
        'selection_gaps': selected,
        'selection_error': error,
    })
    return source, selected


def evaluate_member(skill_id, skill_text, cfg, datasets, refs, root, client, executor):
    """Return mean selection gaps and an ordered source list for every problem family."""
    root = Path(root).resolve() / 'skills' / skill_id
    repeats, budget = cfg['repeats'], cfg['inner_budget']
    if type(repeats) is not int or repeats < 1 or type(budget) is not int or budget < 1:
        raise ValueError('The repeat count and inner budget must be positive integers.')
    futures = {}
    for family in FAMILIES:
        signature = _digest([skill_id, skill_text, family, TASKS[family], CONTRACT, budget,
                             datasets['design'][family], refs['design'][family],
                             datasets['selection'][family], refs['selection'][family]])
        for replica in range(repeats):
            path = root / family / f'replica-{replica}'
            futures[family, replica] = executor.submit(
                _one_replica, path, _digest([signature, replica]), skill_text,
                family, budget, datasets, refs, client)
    try:
        entries = {key: f.result() for key, f in futures.items()}
    except BaseException:
        for future in futures.values():
            future.cancel()
        raise
    bundles = {f: [entries[f, i][0] for i in range(repeats)] for f in FAMILIES}
    selection = {f: _mean_by_case([entries[f, i][1] for i in range(repeats)])
                 for f in FAMILIES}
    return selection, bundles


def score_frozen(bundles, cases, refs):
    """Return averaged gaps and every replicate's row in its original order."""
    matrices = {}
    for family in FAMILIES:
        if not bundles[family]:
            raise ValueError(f'No frozen replicate for {family}')
        # Two independently designed runs sometimes keep the exact same program.
        # Its deterministic execution can be reused without removing either repeat.
        scored = {}
        for source in bundles[family]:
            if source not in scored:
                scored[source] = _gaps(source, cases[family], refs[family])[0]
        matrices[family] = [scored[source] for source in bundles[family]]
    return {family: _mean_by_case(rows) for family, rows in matrices.items()}, matrices
