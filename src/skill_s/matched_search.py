"""Two-source-task Skill-S search, followed by fresh designs under frozen skills."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random
import re
from statistics import fmean

from skill_s.agent import InvalidCandidate, design_heuristic
from skill_s.evaluation import CONTRACT, TASKS
from skill_s.experiment import save, score_source
from skill_s.outer import CS, LS, SEEDS
from skill_s.experience_cards import build_cards, render_cards

SOURCE_FAMILIES = ('tsp', 'cvrp')
HEADINGS = ('## Design principle', '## TSP', '## CVRP', '## Failure modes')
FORMAT = ('Return one Markdown skill with exactly these second-level headings, in order:\n'
          + '\n'.join(HEADINGS) +
          '\nDescribe one actionable constructive design principle and its application to each '
          'of the two supplied routing tasks. Write "None identified" when no specific failure '
          'mode is known. Return the skill itself; the inner agent will write the code.')
HEURISTIC_BUDGET = 3
REPEATS = 3
POPULATION = 10
GENERATIONS = 3


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=False).encode()).hexdigest()


def _immutable(path, value):
    if path.exists():
        if _read(path) != value:
            raise ValueError(f'Run inputs or lineage changed at {path}')
    else:
        save(path, value)


def _score(source, cases, refs, execute):
    if len(cases) != len(refs) or not cases:
        raise ValueError('Expected one reference per instance.')
    return score_source(source, cases, refs, execute)


def _eligible_skill(text):
    lines = text.splitlines()
    markers = [n for n, line in enumerate(lines) if line.startswith('## ')]
    return (tuple(lines[n].strip() for n in markers) == HEADINGS
            and all(any(line.strip() for line in lines[n+1:end])
                    for n, end in zip(markers, markers[1:]+[len(lines)]))
            and not re.search(r'\bbins?\b|\b(b\.p\.|bin[- ]?packing)\b', text, re.I))


def _propose(client, path, prompt):
    response = client.model(prompt, path/'proposal.json', kind='skill')
    for attempt in range(4):
        if _eligible_skill(response):
            return response
        # A rejected document never enters another prompt; training is source-only.
        retry = (prompt + '\nThe previous response did not satisfy the required format. '
                 'Write a fresh document using only the two requested tasks and four headings.')
        response = client.model(retry, path/f'proposal-retry-{attempt+1}.json', kind='skill')
    if not _eligible_skill(response):
        raise RuntimeError(f'Multiple malformed skill proposals at {path}')
    return response


def _pool_quality(vector):
    # Equal numbers of cases per source family, so pooled case weights are uniform.
    return sum(v is None for v in vector), sum(v for v in vector if v is not None)


def _merge(a, b):
    return tuple(y if x is None else x if y is None else min(x, y)
                 for x, y in zip(a, b, strict=True))


def _vector(member):
    return tuple(x for f in SOURCE_FAMILIES for x in member['selection_gaps'][f])


def _select(pool):
    candidates = list(pool)
    chosen = [min(candidates, key=lambda m: _pool_quality(_vector(m)))]
    candidates.remove(chosen[0])
    coverage = _vector(chosen[0])
    while len(chosen) < POPULATION:
        member = min(candidates, key=lambda m: (_pool_quality(_merge(coverage, _vector(m))),
                                                 _pool_quality(_vector(m))))
        candidates.remove(member)
        chosen.append(member)
        coverage = _merge(coverage, _vector(member))
    return chosen, coverage


def _separation(pair):
    both = list(zip(_vector(pair[0]), _vector(pair[1]), strict=True))
    return (sum((x is None) != (y is None) for x, y in both),
            sum(abs(x-y) for x,y in both if x is not None and y is not None))


def _parent_text(member, experience_cards):
    text = member['skill']
    if experience_cards:
        text += '\n\n' + render_cards(member['experience_cards'])
    return text


def _parent_prompt(pop, slot, rng, *, experience_cards=False):
    if not pop:
        return 'init', [], (f'Create a constructive heuristic-design skill. Explore '
                            f'{SEEDS[slot % len(SEEDS)]}.\n{FORMAT}')
    if rng.random() < 0.5:
        pairs = list(combinations(pop, 2))
        rng.shuffle(pairs)
        pairs.sort(key=_separation, reverse=True)
        parents = rng.choices(pairs, weights=[1/i for i in range(1,len(pairs)+1)])[0]
        body = f"{CS}\n\nParent A:\n{_parent_text(parents[0], experience_cards)}\n\nParent B:\n{_parent_text(parents[1], experience_cards)}"
        return 'CS', [m['id'] for m in parents], f'{body}\n\n{FORMAT}'
    ranked = sorted(pop, key=lambda m: _pool_quality(_vector(m)))
    parent = rng.choices(ranked, weights=[1/i for i in range(1,len(ranked)+1)])[0]
    return 'LS', [parent['id']], f"{LS}\n\nParent:\n{_parent_text(parent, experience_cards)}\n\n{FORMAT}"


def _episode_signature(skill, family, cases, refs, selection, selection_refs):
    task = TASKS[family] + '\n' + CONTRACT
    return _digest([skill, task, HEURISTIC_BUDGET, cases, refs, selection, selection_refs])


def _design(path, skill, family, cases, refs, selection, selection_refs, client, execute):
    path.mkdir(parents=True, exist_ok=True)
    task = TASKS[family] + '\n' + CONTRACT
    sig = _episode_signature(skill, family, cases, refs, selection, selection_refs)
    end = path/'result.json'
    if end.exists():
        existing = _read(end)
        if existing['signature'] != sig:
            raise ValueError(f'Stale design at {end}')
        return existing
    turn = 0
    gaps_by_turn = []

    def propose(prompt):
        nonlocal turn
        turn += 1
        return client.model(prompt, path/f'turn-{turn:02d}-response.json', kind='heuristic')

    def evaluate(source):
        cache = path/f'turn-{turn:02d}-score.json'
        key = _digest([sig, source])
        if cache.exists():
            row = _read(cache)
            if row['signature'] != key:
                raise ValueError(f'Design score inputs differ at {cache}')
        else:
            gaps,error = _score(source, cases, refs, execute)
            row = {'signature':key,'gaps':gaps,'error':error}
            save(cache,row)
        gaps_by_turn.append(row['gaps'])
        if row['error'] is not None:
            raise InvalidCandidate(row['error'])
        return fmean(row['gaps'])

    run = design_heuristic(task,skill,budget=HEURISTIC_BUDGET,propose=propose,evaluate=evaluate)
    source = run.best.source if run.best else None
    trials = [{**asdict(t),'gaps':g} for t,g in zip(run.trials, gaps_by_turn,strict=True)]
    result = {'signature':sig, 'source':source, 'design_trials':trials}
    if selection is not None:
        values, error = _score(source, selection, selection_refs, execute)
        result.update(selection_gaps=values,selection_error=error)
    save(end,result)
    return result


def _submit_runs(path, skill, cases, refs, selection, selection_refs, client, pool, execute):
    futures = {}
    for family in cases:
        for repeat in range(REPEATS):
            result = pool.submit(_design,path/family/f'replica-{repeat}',skill,family,
                                 cases[family],refs[family],
                                 selection[family] if selection is not None else None,
                                 selection_refs[family] if selection_refs is not None else None,
                                 client,execute)
            futures[family,repeat] = result
    return {f:[futures[f,j].result() for j in range(REPEATS)] for f in cases}


def initial_source_digest(initial):
    """Fingerprint only the independent, generation-zero source files shared by both arms."""
    digest = sha256()
    for i in range(POPULATION):
        slot = f'g000-s{i:03d}'
        paths = [Path(slot)/'member.json']
        paths.extend(Path(slot)/family/f'replica-{rep}'/'result.json'
                     for family in SOURCE_FAMILIES for rep in range(REPEATS))
        for rel in paths:
            digest.update(str(rel).encode('utf-8'))
            digest.update(sha256((initial/rel).read_bytes()).digest())
    return digest.hexdigest()


def _initial_runs(path, skill, cases, refs, selection, selection_refs):
    runs = {}
    for family in SOURCE_FAMILIES:
        expected = _episode_signature(skill, family, cases[family], refs[family],
                                      selection[family], selection_refs[family])
        runs[family] = []
        for rep in range(REPEATS):
            source = path/family/f'replica-{rep}'/'result.json'
            run = _read(source)
            if (run['signature'] != expected or len(run['design_trials']) != HEURISTIC_BUDGET
                    or len(run['selection_gaps']) != len(selection[family])):
                raise ValueError(f'Mismatched initial heuristic search at {source}')
            runs[family].append(run)
    return runs


def train(directory, client, data, refs, seed, *, execute, workers=4, experience_cards=False,
          initial_members=None):
    """Run four generations of two-family Skill-S; return ordered frozen skill records."""
    directory = Path(directory).resolve()
    directory.mkdir(parents=True,exist_ok=True)
    cases = {f:data['design'][f] for f in SOURCE_FAMILIES}
    selection = {f:data['selection'][f] for f in SOURCE_FAMILIES}
    design_refs = {f:refs['design'][f] for f in SOURCE_FAMILIES}
    selection_refs = {f:refs['selection'][f] for f in SOURCE_FAMILIES}
    if len({len(rows) for rows in selection.values()}) != 1:
        raise ValueError('Sources must have equal selection counts for pooled scoring.')
    initial = None if initial_members is None else Path(initial_members).resolve()
    if initial is not None and (directory == initial or initial.is_relative_to(directory)
                                or directory.is_relative_to(initial.parent)):
        raise ValueError('Use a separate directory for a new matched run.')
    config = {'seed':seed, 'population':POPULATION, 'generations':GENERATIONS,
              'repeats':REPEATS, 'turns':HEURISTIC_BUDGET,
              'families':list(SOURCE_FAMILIES),
              'data_sha256':_digest([cases, design_refs, selection, selection_refs])}
    if initial is not None:
        if _read(initial.parent/'train-config.json') != config:
            raise ValueError('Initial population belongs to a different training protocol.')
        config['initial_source_sha256'] = initial_source_digest(initial)
    if experience_cards:
        config['experience_cards'] = 'six-design-searches-v1'
    _immutable(directory/'train-config.json', config)
    pop = []
    history = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for g in range(GENERATIONS+1):
            fresh = []
            for i in range(POPULATION):
                label = f'g{g:03d}-s{i:03d}'
                path = directory/'members'/label
                path.mkdir(parents=True, exist_ok=True)
                rng = random.Random(f'{seed}:operator:{g}:{i}')
                op, parents, prompt = _parent_prompt(pop, i, rng, experience_cards=experience_cards)
                reuse_initial = g == 0 and initial is not None
                if reuse_initial:
                    archived = _read(initial/label/'member.json')
                    skill = archived['skill']
                    if (not _eligible_skill(skill) or archived['operator'] != 'init'
                            or archived['parents'] or archived['id'] != label):
                        raise ValueError(f'Invalid generation-zero record at {label}')
                else:
                    skill = _propose(client, path, prompt)
                sig = _digest([label, skill, op, parents, prompt])
                if reuse_initial and sig != archived['signature']:
                    raise ValueError(f'Starter prompt or skill differs at {label}')
                result_file = path/'member.json'
                if result_file.exists():
                    member = _read(result_file)
                    if (member['signature'] != sig
                            or ('experience_cards' in member) != experience_cards):
                        raise ValueError(f'Stale lineage or card mode at {result_file}')
                else:
                    if reuse_initial:
                        runs = _initial_runs(initial/label, skill, cases, design_refs,
                                             selection, selection_refs)
                    else:
                        runs = _submit_runs(path, skill, cases, design_refs, selection,
                                            selection_refs, client, pool, execute)
                    profiles = {family: [None if None in col else fmean(col) for col in
                                         zip(*(r['selection_gaps'] for r in repeats), strict=True)]
                                for family, repeats in runs.items()}
                    if reuse_initial and profiles != archived['selection_gaps']:
                        raise ValueError(f'Computed starter selection scores differ at {label}')
                    member = {'id':label, 'skill':skill, 'operator':op, 'parents':parents,
                              'signature':sig, 'selection_gaps':profiles}
                    if experience_cards:
                        member['experience_cards'] = build_cards(runs)
                    save(result_file, member)
                fresh.append(member)
            pop, coverage = _select(pop+fresh)
            step = {'generation':g,'survivors':[m['id'] for m in pop],
                    'missing':coverage.count(None),
                    'mean_gap':None if None in coverage else fmean(coverage)}
            if g == 0 and initial is not None and step != _read(initial.parent/'generation-0.json'):
                raise ValueError('Initial survivor order or coverage differs from the archived run.')
            _immutable(directory/f'generation-{g}.json',step)
            history.append(step)
    frozen=[{'id':m['id'],'skill':m['skill']} for m in pop]
    _immutable(directory/'freeze.json',{'history':history,'slots':frozen})
    return frozen


def design_frozen(directory, client, practice, practice_refs, *, execute, workers=4):
    """Fresh three-by-three searches per frozen slot and task. No held-out inputs."""
    directory=Path(directory).resolve()
    if set(practice)!=set(TASKS) or set(practice_refs)!=set(TASKS):
        raise ValueError('Expected a practice split for each of the final three tasks.')
    final=_read(directory/'freeze.json')['slots']
    outputs={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for slot in final:
            path=directory/'fresh-designs'/slot['id']
            runs=_submit_runs(path,slot['skill'],practice,practice_refs,None,None,client,pool,execute)
            outputs[slot['id']]={f:[r['source'] for r in family_runs] for f,family_runs in runs.items()}
    _immutable(directory/'fresh-sources.json',outputs)
    return outputs
