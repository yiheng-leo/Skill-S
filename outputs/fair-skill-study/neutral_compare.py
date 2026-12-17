"""Paired fresh evaluation of the same three initial skills, native SkillOpt and Skill-S.

Run prepare after neutral_control.py prepare. No training is launched here.
Only score can request model calls, after all nine native chains and all
three Skill-S runs have finished and their final documents are locked.
"""
import argparse
import fcntl
import json
from statistics import fmean

from assess import ROOT, FAMILIES, ORDER, digest, interval, make_panel, metrics, read, write
from replicate_hybrid import cases_in, fingerprint, lock_json
from run_gap import Stage, fresh
# The shared evaluator loads another research directory containing its own report.py.
from neutral_harness import COHORTS, COMMON, NATIVE, shared

METHODS = ('initial', 'native', 'skills','individual')
PAIRS = (('skills', 'native'), ('skills', 'initial'), ('native', 'initial'),('skills','individual'))
READOUT = 'fair-neutral-readout'
SKILLS = 'fair-neutral-skills'


class NeutralStage(Stage):
    @property
    def out(self):
        return ROOT / 'neutral-study' / self.name


def stage_for(cohort):
    return NeutralStage(f'cohort-{cohort}', COHORTS[cohort], 36, 3, 40,
                        f'matched-priors-{cohort}-20261212/v1', READOUT, METHODS)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def starters(stage):
    base = ROOT / 'neutral-native' / stage.name
    prior = read(base / 'protocol.json')
    texts = read(base / 'starters.json')
    require(prior['seeds'] == list(stage.seeds) and prior['common'] == COMMON
            and prior['native'] == NATIVE and prior['panel_sha256'] == shared.digest(shared.CASES)
            and prior['starter_sha256'] == shared.digest(texts)
            and len(texts) == 3 and all(t.strip() for t in texts) and len(set(texts)) == 3,
            f'Inconsistent initial documents or training panel in {base}')
    return texts


def prepare(stage):
    """Lock a new 120-case panel and reject overlaps on actual input data."""
    initial = starters(stage)
    panel = make_panel(shared.benchmarks, panel_key=stage.salt)
    for row in panel:
        row['id'] = f'neutral-{stage.seeds[0]}-' + row['id']
    keys = set(map(fingerprint, panel))
    require(len(keys) == len(panel) == 120 and not keys.intersection(map(fingerprint, cases_in(shared.CASES))),
            'Panel repeats a case or overlaps the training data')
    provenance = {}
    for file in sorted(ROOT.parent.rglob('instances.json')):
        if file == stage.out / 'instances.json':
            continue
        fingerprints = set(map(fingerprint, cases_in(read(file))))
        require(not keys.intersection(fingerprints), f'Panel overlaps {file}')
        provenance[str(file.relative_to(ROOT.parent))] = len(fingerprints)
    plan = dict(seeds=list(stage.seeds), salt=stage.salt, namespace=stage.namespace,
                methods=list(stage.methods), panel_sha=digest(panel), training_cases=digest(shared.CASES),
                initial_sha=digest(initial), skill_slots=3, repetitions=stage.repeats,
                drafts=2, cases_per_family=stage.maps_per_family, opportunities=stage.slots,
                primary='skills vs native', aggregation=ORDER,
                pairing='same seed, slot, draw, family and draft. Same text in same slot shares code.')
    lock_json(stage.out / 'plan.json', plan)
    lock_json(stage.out / 'instances.json', panel)
    write(stage.out / 'panel-check.json', dict(panel_sha=digest(panel), unique_cases=len(keys),
                                              checked_panels=provenance))
    return plan


def native_texts(seed, initial):
    result = []
    for slot, text in enumerate(initial):
        path = ROOT / 'neutral-native' / f'seed-{seed}' / f'chain-{slot}'
        history = read(path / 'history.json')
        final = read(path / 'final.json')
        require(len(history) == 12 and history[0]['skill'] == text == (path / 'initial.md').read_text()
                and all(row['slot'] == slot for row in history)
                and final['skill'] == (path / 'native' / 'best_skill.md').read_text()
                and (final['cache_tag'] == f'{COMMON}/{seed}/initial/{slot}'
                     or final['cache_tag'].startswith(f'{NATIVE}/{seed}/chain-{slot}/')),
                f'Unexpected native history, initial document or export in {path}')
        result.append(final['skill'])
    return result


def skills_texts(seed, initial):
    path = ROOT / 'neutral-skills' / f'seed-{seed}'
    state, final = (read(path / name) for name in ('state.json', 'final.json'))
    cfg, members = state['config'], state['members']
    require(cfg == final['config'] and cfg['seed'] == seed and cfg['starters'] == initial
            and cfg['arm'] == SKILLS and cfg['common'] == COMMON
            and len(members) == 18 and len(state['history']) == 36 and len(state['rounds']) == 6
            and [m['skill'] for m in members[:3]] == initial, f'Inconsistent Skill-S state in {path}')
    for i, member in enumerate(members):
        tag = f"{SKILLS}/{seed}/{member['id']}"
        first = f'{COMMON}/{seed}/initial/{i}' if i < 3 else tag + '/a'
        history = state['history'][2*i:2*i+2]
        require(member['tags'] == [first, tag + '/b'] == [r['tag'] for r in history]
                and [r['draw'] for r in history] == [1, 2]
                and all(r['candidate_id'] == member['id'] for r in history),
                f'Inconsistent draw history for {tag}')
    lookup = {m['id']: m['skill'] for m in members}
    retained = state['rounds'][-1]['retained']
    texts = [d['skill'] for d in final['docs']]
    require(len(lookup) == 18 and [d['id'] for d in final['docs']] == retained
            and texts == [lookup[k] for k in retained], f'Final Skill-S export changed in {path}')
    return texts


def individual_top_three(seed, selected):
    """Ablate just the last set decision. Match common slots for paired code draws."""
    state=read(ROOT/'neutral-skills'/f'seed-{seed}'/'state.json')
    lookup={m['id']:m for m in state['members']}
    candidates=[lookup[k] for k in state['rounds'][-2]['retained']]+state['members'][-3:]
    texts={}
    for m in candidates:texts.setdefault(m['skill'],m['individual'])
    ranked=sorted(texts, key=lambda t:-texts[t])[:3]
    common=[t if t in ranked else None for t in selected]
    fill=iter(t for t in ranked if t not in common)
    return [t if t else next(fill) for t in common]

def freeze(stage, plan):
    initial = starters(stage)
    require(digest(initial) == plan['initial_sha'], 'Initial document lock changed')
    docs = {m: {} for m in stage.methods}
    for s in stage.seeds:
        docs['initial'][str(s)] = initial
        docs['native'][str(s)] = native_texts(s, initial)
        docs['skills'][str(s)] = skills_texts(s, initial)
        docs['individual'][str(s)] = individual_top_three(s,docs['skills'][str(s)])
        for m in stage.methods:
            texts = docs[m][str(s)]
            # Keep duplicate texts in their original slots if an optimizer converges to them.
            require(len(texts) == 3 and all(t.strip() for t in texts), f'Missing document in {m}/{s}')
    frozen = dict(plan=plan, docs=docs, signature=digest([plan, docs]))
    lock_json(stage.out / 'frozen.json', frozen)
    return frozen


def report(stage, frozen):
    panel = read(stage.out / 'instances.json')
    raw = read(stage.out / 'scores.json')
    require(raw['signature'] == frozen['signature']
            and digest(panel) == raw['panel_hash'] == frozen['plan']['panel_sha'],
            'Scores do not match frozen skills and panel')
    by = {m: {} for m in stage.methods}
    means, shared_draws = {}, {}
    for m in stage.methods:
        for s in stage.seeds:
            rows = raw['results'][m][str(s)]
            for row in rows:
                j, r = row['slot'], row['rep']
                sha = digest(frozen['docs'][m][str(s)][j])
                tag = f'{stage.namespace}/{s}/{j}/{r}/{sha[:24]}'
                require(row['method'] == m and row['seed'] == s and row['skill_sha'] == sha
                        and row['tag'] == tag, f'Unpaired readout in {m}/{s}')
                sig = digest([sha, row['sources'], row['scores'], row['errors']])
                require(shared_draws.setdefault(tag, sig) == sig, f'Mismatched shared draw {tag}')
            stats = metrics(rows, panel, n_reps=stage.repeats)
            best = []
            for family in FAMILIES:
                indices = [i for i, case in enumerate(panel) if case['family'] == family]
                best.append(max(fmean(v[i] for i in indices) for v in stats['per_instance_skill']))
            stats['within_family_gain'] = stats['set'] - fmean(best)
            stats['worst_fifth'] = fmean(sorted(stats['per_instance_set'])[:len(panel)//5])
            by[m][str(s)] = stats
        means[m] = {k: fmean(v[k] for v in by[m].values()) for k in
                    ('set', 'best_single', 'gain', 'within_family_gain', 'worst_fifth', 'invalid_case_draws')}
        means[m]['by_family'] = {f: fmean(v['by_family'][f] for v in by[m].values()) for f in FAMILIES}
    comparisons = {}
    for a, b in PAIRS:
        delta = {s: by[a][s]['set'] - by[b][s]['set'] for s in by[a]}
        vec = [fmean(by[a][s]['per_instance_set'][i] - by[b][s]['per_instance_set'][i]
                     for s in by[a]) for i in range(len(panel))]
        comparisons[f'{a} vs {b}'] = dict(delta=fmean(delta.values()), by_seed=delta,
                                          conditional_case_interval=interval(vec, panel))
    result = dict(means=means, by_seed=by, comparisons=comparisons, panel_sha=digest(panel),
                  signature=frozen['signature'], unique_draws=len(shared_draws),
                  interpretation='Per-case best is an oracle. Intervals condition on these seeds and code draws.')
    write(stage.out / 'results.json', result)
    print(json.dumps(dict(means=means, comparisons=comparisons), indent=2))
    return result


def run(stage, command, workers=3):
    stage.out.mkdir(parents=True, exist_ok=True)
    with (stage.out / '.readout.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if command != 'prepare':
            require(all((stage.out / name).exists() for name in ('plan.json', 'instances.json')),
                    'Prepare the held-out panel first')
        plan = prepare(stage)
        if command == 'prepare':
            print(f'Locked {stage.out}, 120 cases, SHA256 {plan["panel_sha"]}')
            return plan
        frozen = freeze(stage, plan)
        if command == 'score' and not (stage.out / 'scores.json').exists():
            # Existing helper shares identical tags, finishes all draws before testing,
            # and scores the selected programs through assess.score_draw.
            fresh(stage, frozen, workers)
        return report(stage, frozen)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('prepare', 'score', 'report'))
    parser.add_argument('--cohort', type=int, choices=COHORTS, required=True)
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=3)
    args = parser.parse_args()
    run(stage_for(args.cohort), args.command, args.workers)
