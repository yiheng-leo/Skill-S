"""Train a set of three reusable skill texts on constructive design tasks.

Run with the study Python environment: python skills_train.py SEED. Each
generation evaluates three proposals from the same set of parents. Decisions
use design and selection rows only. A complete inner record (both programs,
design scores, selection scores) is saved by fair_shared.evaluate.
"""
import argparse
import fcntl
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parent
FAMILIES = ('tsp', 'cvrp', 'bp')
PROTOCOL = 'design-both-anchor-v1'
SYSTEM = """Write one reusable English skill for an agent designing deterministic constructive heuristics. Give a coherent task-neutral decision procedure in 100 to 240 words. The agent gets only this text and a problem interface. Make expensive operations bounded. Specify which feasible action wins, the units of the comparison, the deterministic tie rule and what to do when information is unavailable. Only use information the future agent can legally observe. Use plain text or compact pseudocode. Return the skill itself. Avoid task-specific sections, problem names, instance IDs, benchmark labels, references to other skills, and invented results."""

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False))
    tmp.replace(path)


def envelope(members, field):
    return [max(row) for row in zip(*(m[field] for m in members), strict=True)]


def merit(members):
    coverage = (fmean(envelope(members, 'design_both')) + fmean(envelope(members, 'selection'))) / 2
    anchor = max(m['individual'] for m in members)
    return 0.75 * coverage + 0.25 * anchor


def choose(old, new):
    # Iteration order keeps the incumbent when a proposal ties it exactly.
    unique = {}
    for m in old + new:
        unique.setdefault(m['skill'], m)
    pool = list(unique.values())
    return list(max(combinations(pool, min(3, len(pool))), key=merit))


def observed_record(env, result, tag, text, mid, operator, parent_ids):
    rows = list(env.CASES['design'])
    iters = {}
    errors = {}
    selected_sources = {}
    for family in FAMILIES:
        trials = result['trials'][family]
        if len(trials) != 2:
            raise ValueError('The two-draft protocol requires exactly two records per family.')
        scores = [t['design'] for t in trials]
        count = sum(c['family'] == family for c in rows)
        if not all(len(s) == count for s in scores):
            raise ValueError(f'Misaligned design instances for {family}.')
        iters[family] = iter(fmean(row) for row in zip(*scores, strict=True))
        errors[family] = [str(t.get('error') or '')[:240] for t in trials]
        selected_sources[family] = result['sources'][family]
    both = [next(iters[c['family']]) for c in rows]
    selection = result['selection']
    if len(selection) != len(env.CASES['selection']) or not all(map(math.isfinite, both + list(selection))):
        raise ValueError('Unusable skill evaluation.')
    return dict(id=mid, operator=operator, parents=parent_ids, eval_tag=tag, skill=text,
                design_both=both, design=result['design'], selection=selection,
                individual=(fmean(both)+fmean(selection))/2,
                sources=selected_sources, errors=errors)


def design_evidence(parents, cases):
    """Only design scores and observed candidate code enter model prompts."""
    groups = {}
    for i, c in enumerate(cases):
        groups.setdefault((c['family'], c.get('group', 'all')), []).append(i)
    lines = ['Observed mean design scores. Higher is better. The two drafts are averaged for each instance.']
    for (family, group), idx in groups.items():
        scores = ', '.join(f"{m['id']} {fmean(m['design_both'][i] for i in idx):+.2f}" for m in parents)
        lines.append(f'{family} / {group}: {scores}')
    return '\n'.join(lines)


def operator_prompt(generation, slot, parents, cases):
    parents = sorted(parents, key=lambda m: m['individual'], reverse=True)
    anchor = parents[0]
    first = envelope(parents, 'design_both')
    hard = sorted(range(len(first)), key=lambda i: (first[i], i))
    # Second CS/LS looks beyond the weakest family to avoid duplicate proposals.
    family_order = sorted(FAMILIES, key=lambda f: fmean(first[i] for i,c in enumerate(cases) if c['family'] == f))
    focus = family_order[0 if slot in (0, 1) else 1]
    rows = [i for i in hard if cases[i]['family'] == focus]
    if slot == 0:
        op, group = 'LS', [anchor]
        goal = ('Revise the strongest generalist. Preserve its defensible fallback and improve one systematic source of loss. '
                'Choose a minimal implementable change. Resolve any ambiguous sign, feasibility requirement, or missing-information fallback.')
    elif slot == 1 or generation % 2:
        op, group = 'CS', parents
        goal = ('Propose an independent decision principle which can beat the existing set on its uncovered design cases. '
                'It can share a fallback with its parents, but specify when it chooses a different action. '
                'Do not combine every idea into an unimplementable list.')
    else:
        op = 'LS'
        specialist = max(parents, key=lambda m: fmean(m['design_both'][i] for i in rows))
        group = [specialist]
        goal = ('Refine this parent on a difficult region while preserving the moves that already work. '
                'Give an operational trigger and a deterministic ranking rule.')
    focus_rows = rows[:3] + rows[-1:]
    obs = []
    for i in focus_rows:
        c = cases[i]
        scores = ', '.join(f"{m['id']} {m['design_both'][i]:+.1f}" for m in parents)
        obs.append(f"{c['family']} / {c.get('group','all')} ({c.get('id',i)}): {scores}")
    excerpts = []
    for m in group:
        errs = [e for e in m['errors'][focus] if e]
        code = m['sources'][focus]
        if len(code) > 2800:
            code = code[:1400] + '\n[excerpt omitted]\n' + code[-1400:]
        excerpts.append(f"Skill {m['id']}:\n{m['skill']}\nObserved retained implementation for {focus}:\n{code}\n"
                        + ('Observed draft failures: ' + '; '.join(errs) if errs else ''))
    text = '\n\n'.join((goal, design_evidence(parents, cases), 'Observed examples:\n' + '\n'.join(obs),
                        '\n\n'.join(excerpts),
                        'Use the observed implementations to identify what the agent actually did. A sharp performance difference is a clue, not proof of its cause. Derive your own alternative or refinement, including a concrete comparison an agent can implement and a fallback when that comparison lacks evidence.',
                        'The generated skill must be usable unchanged by a fresh agent.'))
    return op, [m['id'] for m in group], text


def _train(seed, env, directory, rounds, *, protocol=PROTOCOL, arm='fair-skills',
           system=SYSTEM, proposal_tokens=600, proposer=None):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'state.json'
    budgets = {'protocol': protocol, 'seed': seed, 'rounds': rounds, 'starters': list(env.STARTERS)}
    if path.exists():
        state = json.loads(path.read_text())
        if state['config'] != budgets:
            raise ValueError('Training configuration differs from checkpoint.')
    else:
        state = {'config': budgets, 'members': [], 'history': [], 'rounds': []}
    if len(env.STARTERS) != 3 or len(set(env.STARTERS)) != 3:
        raise ValueError('Expected three distinct shared starters.')
    while len(state['history']) < (rounds + 1)*3:
        index = len(state['history'])
        generation, slot = divmod(index, 3)
        by_id = {m['id']: m for m in state['members']}
        old = [] if generation == 0 else [by_id[k] for k in state['rounds'][-1]['retained']]
        mid = f's{index+1:02d}'
        tag = f'{arm}/{seed}/{mid}'
        if generation == 0:
            tag = f'fair-common/{seed}/initial/{slot}'
            op, parent_ids, skill = 'initial', [], env.STARTERS[slot]
        elif proposer is not None:
            op, parent_ids, skill = proposer(env, tag, generation, slot, old)
        else:
            op, parent_ids, prompt = operator_prompt(generation, slot, old, env.CASES['design'])
            skill = env.llm(tag+'/propose', prompt, system=system, temperature=.3, max_tokens=proposal_tokens).strip()
        twin = next((m for m in state['members'] if m['skill'] == skill), None)
        if skill and twin is None:
            record = env.evaluate(tag, skill)
            member = observed_record(env, record, tag, skill, mid, op, parent_ids)
            state['members'].append(member)
        else:
            member = twin
        new_ids = [r['candidate_id'] for r in state['history'][generation*3:] if r['candidate_id']]
        if member:
            new_ids.append(member['id'])
        by_id.update({m['id']:m for m in state['members']})
        chosen = choose(old, [by_id[k] for k in new_ids])
        snapshot = dict(generation=generation, slot=slot, candidate_id=member['id'] if member else None,
                        tag=tag, operator=op, parents=parent_ids, duplicate=twin is not None,
                        retained=[m['id'] for m in chosen], merit=merit(chosen),
                        selection_mean=fmean(envelope(chosen,'selection')),
                        design_mean=fmean(envelope(chosen,'design_both')))
        state['history'].append(snapshot)
        if slot == 2:
            state['rounds'].append(dict(snapshot))
        write_json(path,state)
        print(f"Skill-S {seed} {index+1}/{3*(rounds+1)} {op} selection {snapshot['selection_mean']:.3f}",flush=True)
    by_id = {m['id']:m for m in state['members']}
    final = dict(config=budgets,docs=[by_id[k] for k in state['rounds'][-1]['retained']])
    if len(final['docs']) != 3:
        raise ValueError('Incomplete skill set.')
    write_json(directory/'final.json',final)
    return final


def train(seed, env, directory, rounds=11, **proposal_settings):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory/'.train.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _train(seed, env, directory, rounds, **proposal_settings)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seed',type=int)
    args = parser.parse_args()
    import fair_shared
    train(args.seed, fair_shared, ROOT/'skills'/f'seed-{args.seed}')
