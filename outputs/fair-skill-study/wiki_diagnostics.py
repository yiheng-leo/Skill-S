"""Offline audit of Wiki Skill-S training. Run with python3 wiki_diagnostics.py."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
from statistics import fmean
import sys
import tempfile

from assess import digest, FAMILIES
from format_curves import extract, METHODS, SLOTS
from report import read
from skills_train import PROTOCOL as ORIGINAL
import wiki_peer
from wiki_train import PROTOCOL, ROOT, evidence, signature, summarize_batch


def audit_seed(root, seed, arm='wiki'):
    folder = root / arm / f'seed-{seed}'
    state = read(folder / 'state.json')
    cases = read(root / 'instances.json')['design']
    packets = {}
    seen = set()
    total = Counter()
    snapshots = []
    example = None
    previous = []
    members = {m['id']: m for m in state['members']}
    for member in state['members']:
        mid = member['id']
        tag = member['eval_tag']
        record = read(root / 'records' / (tag + '.json'))
        raw = read(folder / 'evidence' / (mid + '.json'))
        reconstructed = evidence(record, member, cases)
        generation = raw['generation']
        if generation and arm == 'wiki-peer':
            preceding = [members[key] for key in state['rounds'][generation - 1]['retained']]
            wiki_peer.annotate(reconstructed, member, preceding, cases)
        if not (record['tag'] == raw['source_tag'] == tag and
                record['skill'] == raw['skill'] == member['skill'] and
                record['design'] == member['design'] and reconstructed == raw['rows']):
            raise ValueError(f'Evidence differs from saved heuristic trials in {seed}/{mid}')
        total['evaluated_skills'] += 1
    for generation in range(1, 12):
        book = read(folder / 'wiki' / f'round-{generation:02d}.json')
        batch = summarize_batch(state, generation - 1, folder)
        if (book['batch'] != batch or book['previous_notes'] != previous or
                book['input_signature'] != signature([seed, generation, previous, batch])):
            raise ValueError(f'Wiki input changed at seed {seed}, round {generation}')
        current = {p['id']: p for p in batch['packets']}
        allowed = set(current) | {r for n in previous for r in n['refs']}
        packets.update(current)
        dropped = {p['id'].split('.')[0] for p in current.values() if not p['retained']}
        counts = Counter(rounds=1, calls=int(book['called']), fallback_rounds=int(book['compiler_fallback']),
                         rejected_candidates_available=len(dropped))
        cited = set()
        for note in book['notes']:
            refs = set(note['refs'])
            if not refs or not refs <= allowed:
                raise ValueError(f'Unknown or expired citation in {seed}/{generation}')
            rejected = {ref for ref in refs if not packets[ref]['retained']}
            cited.update(ref.split('.')[0] for ref in rejected)
            counts['note_entries'] += 1
            counts['entries_citing_rejected'] += bool(rejected)
            counts['entries_carrying_older_rejected_evidence'] += bool(rejected - set(current))
            key = (note['observation'], tuple(sorted(refs)))
            if key not in seen:
                counts['distinct_notes'] += 1
                counts['distinct_notes_citing_rejected'] += bool(rejected)
                seen.add(key)
            if rejected and example is None and not book['compiler_fallback']:
                ref = sorted(rejected)[0]
                packet = packets[ref]
                mid = ref.split('.')[0]
                raw = read(folder / 'evidence' / (mid + '.json'))
                row = next(item for item in raw['rows'] if item['id'] == ref)
                example = dict(seed=seed, note_round=generation, candidate_round=raw['generation'],
                               note=note, rejected_reference=ref, raw_tag=raw['source_tag'],
                               group_scores=packet['groups'], raw_case_scores=row['raw_case_scores'])
                if 'versus_previous_set' in row:
                    example['versus_previous_set'] = row['versus_previous_set']
        counts['newly_rejected_candidates_cited'] = len(cited & dropped)
        counts['rounds_citing_rejected'] = int(bool(cited))
        counts['rounds_carrying_older_rejected_evidence'] = int(
            bool(counts['entries_carrying_older_rejected_evidence']))
        for snap in state['history'][3 * generation:3 * generation + 3]:
            call = read(root / 'calls' / snap['tag'] / 'propose.json')
            if not call['request']['messages'][-1]['content'].endswith(json.dumps(book['notes'], ensure_ascii=False)):
                raise ValueError(f'Proposer did not receive saved notes at {snap["tag"]}')
            counts['verified_proposer_prompts'] += 1
        snapshots.append(dict(round=generation, counts=dict(counts),
                              rejected_available=sorted(dropped), rejected_cited=sorted(cited)))
        total.update(counts)
        previous = book['notes']
    return dict(counts=dict(total), rounds=snapshots, first_nonfallback_rejected_example=example)


def deployment_check(root, phase):
    """Recompute scores from cached per-instance costs, with no generated-code execution."""
    directory = root / 'wiki-study' / phase
    study = read(directory / 'results.json')
    frozen = read(directory / 'frozen.json')
    panel = read(directory / 'instances.json')
    data = read(directory / 'scores.json')
    plan = read(directory / 'plan.json')
    namespace = plan['namespace']
    docs = frozen['docs']
    if not (plan == frozen['plan'] and digest(panel) == plan['panel_sha'] ==
            study['panel_sha'] == data['panel_hash'] and len(panel) == 120 and
            digest([plan, docs]) == study['signature'] == frozen['signature'] == data['signature']):
        raise ValueError(f'Inconsistent {phase} hashes')
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
    from skill_s.evaluation import reference_cost
    references = {c['id']: reference_cost(c) for c in panel}
    ledger = {}
    for line in (root / 'usage.jsonl').read_text().splitlines():
        entry = json.loads(line)
        path = entry['path']
        if path.startswith(f'calls/{namespace}/'):
            if path in ledger or entry['kind'] != 'heuristic':
                raise ValueError(f'Duplicate or unexpected deployment charge {path}')
            ledger[path] = entry
    all_paths = set()
    checks = {}
    for method, texts in docs.items():
        paths = set()
        per_seed = {}
        for seed in plan['seeds']:
            saved = study['by_seed'][method][str(seed)]
            raw = data['results'][method][str(seed)]
            grid = {(row['slot'], row['rep']): row for row in raw}
            if len(grid) != 9 or len(raw) != 9:
                raise ValueError('Expected exactly three deployment draws per slot')
            means = []
            for slot, text in enumerate(texts[str(seed)]):
                trials = []
                for rep in range(1, 4):
                    row = grid[slot, rep]
                    tag = f'{namespace}/{seed}/{slot}/{rep}/{digest(text)[:24]}'
                    record = read(root / 'records' / (tag + '.json'))
                    if not (record['tag'] == row['tag'] == tag and record['skill'] == text and
                            record['sources'] == row['sources'] and row['skill_sha'] == digest(text)):
                        raise ValueError(f'Invalid fresh search provenance {tag}')
                    scores = []
                    for family in FAMILIES:
                        paths.update(f'calls/{tag}/inner/{family}/{draft}.json' for draft in (1, 2))
                        cases = [c for c in panel if c['family'] == family]
                        key = digest([record['sources'][family], cases, 'batch8', 'score-v1'])
                        costs = read(directory / 'program-scores' / f'{key}.json')['rows']
                        for case, item in zip(cases, costs, strict=True):
                            if case['id'] != item['case']:
                                raise ValueError(f'Case order differs for {tag}')
                            value = 100 * (references[item['case']] / item['cost'] - 1) if 'cost' in item else -100.
                            scores.append(value)
                    if scores != row['scores']:
                        raise ValueError(f'Raw scores differ from per-instance costs at {tag}')
                    trials.append(scores)
                means.append(list(map(fmean, zip(*trials, strict=True))))
            best = list(map(max, zip(*means, strict=True)))
            if best != saved['per_instance_set'] or means != saved['per_instance_skill']:
                raise ValueError(f'Set aggregation changed for {method}/{seed}')
            per_seed[str(seed)] = fmean(best)
        counts = dict(heuristic=len(paths), input=sum(ledger[p]['input_tokens'] for p in paths),
                      output=sum(ledger[p]['output_tokens'] for p in paths))
        if counts != study['costs'][method + '-test'] or len(paths) != 162:
            raise ValueError(f'Incorrect attributed deployment charges for {method}')
        score = fmean(per_seed.values())
        if not math.isclose(score, study['means'][method]['set'], abs_tol=1e-10):
            raise ValueError(f'Reported deployment mean mismatch for {method}')
        checks[method] = dict(set_score=score, by_seed=per_seed, attributed_test=counts)
        all_paths.update(paths)
    if all_paths != ledger.keys():
        raise ValueError(f'Unmatched {phase} deployment calls')
    return dict(methods=checks, unique_test_calls=len(all_paths), panel_sha=digest(panel))


def collect(root, seeds):
    original = extract(root, 'skills', seeds, ORIGINAL)
    curves = {}
    audits = {}
    series = [('Skill-S', original, METHODS[0]), ('SkillOpt', original, METHODS[1])]
    for folder, label, protocol in [('wiki', 'Skill-S + wiki', PROTOCOL),
                                    ('wiki-peer', 'Skill-S + wiki-peer', wiki_peer.PROTOCOL),
                                    ('procedure', 'Skill-S + procedure', None)]:
        if not all((root / folder / f'seed-{s}' / 'final.json').is_file() for s in seeds):
            continue
        if protocol is None:
            protocol = read(root / folder / f'seed-{seeds[0]}' / 'state.json')['config']['protocol']
        series.append((label, extract(root, folder, seeds, protocol), METHODS[0]))
        if folder != 'procedure':
            audit = {str(s): audit_seed(root, s, folder) for s in seeds}
            counts = Counter()
            for info in audit.values():
                counts.update(info['counts'])
            prefix = folder.replace('-', '_')
            audits[prefix + '_totals'] = dict(counts)
            audits[prefix + '_per_seed'] = audit
    if not audits:
        raise ValueError('Neither wiki arm finished for all requested seeds.')
    for name, data, source in series:
        rows = {str(s): data[source, s][0] for s in seeds}
        curves[name] = dict(seeds=rows, mean=list(map(fmean, zip(*rows.values(), strict=True))))
    checks = {phase: deployment_check(root, phase) for phase in ('test', 'repeat')
              if (root / 'wiki-study' / phase / 'results.json').is_file()}
    return dict(candidate_opportunities=list(SLOTS), selection_curves=curves,
                **audits, deployment_checks=checks,
                interpretation=[
                    'Each point is the actual retained set, taking the best of three on each of 36 selection cases. '
                    'These are training-time implementations, not fresh test scores.',
                    'Rejected means outside the set immediately after the candidate batch. '
                    'The next round reads that batch. The final batch has no later proposer.',
                    'An entry is one note in one round. Distinct notes deduplicate identical text and references within a seed. '
                    'Fallback entries are included in counts.',
                    'Evidence IDs, groups, scores and all CS/LS prompt inclusions were checked against saved records. '
                    'Citation alone does not establish that a conclusion is correct or that the next agent acted on it.'])


def plot(results, seeds, path):
    os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir()) / 'skill-s-mpl-cache'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    styles = {'Skill-S + wiki': ('#00766B', '-'), 'Skill-S': ('#555B71', '--'),
              'SkillOpt': ('#BC5718', '-.'), 'Skill-S + wiki-peer': ('#1761AB', (0, (4, 1))),
              'Skill-S + procedure': ('#943377', (0, (1, 1)))}
    fig, axes = plt.subplots(1, len(seeds) + 1, sharey=True, figsize=(max(10, 3.2 * (len(seeds) + 1)), 3.6),
                             gridspec_kw={'width_ratios': [1.25] + [1] * len(seeds)})
    for ax, seed in zip(axes, (None, *seeds), strict=True):
        ax.set_title('Mean across seeds' if seed is None else f'Seed {seed}', fontsize=11, pad=9)
        if seed is None:
            ax.set_facecolor('#F4F7F8')
            ax.set_ylabel('Retained set score', fontsize=10)
        for name, series in results['selection_curves'].items():
            color, style = styles[name]
            current = series['mean'] if seed is None else series['seeds'][str(seed)]
            ax.step(SLOTS, current, where='post', label=name, lw=2 if seed is None else 1.5,
                    color=color, linestyle=style)
            ax.scatter(SLOTS[-1], current[-1], s=13, color=color, clip_on=False)
        ax.set(xlim=(2, 37), xticks=[3, 12, 24, 36], axisbelow=True)
        ax.grid(axis='y', color='#D9E0E3', lw=.7)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.spines[['top', 'right']].set_visible(False)
    fig.legend(*axes[0].get_legend_handles_labels(), ncol=len(results['selection_curves']),
               loc='upper center', frameon=False, columnspacing=1.3, fontsize=9.5)
    fig.subplots_adjust(left=.06, right=.985, bottom=.19, top=.76, wspace=.18)
    fig.text(.52, .04, 'Cumulative skill candidate opportunities  ·  36 selection instances', ha='center', fontsize=10)
    fig.savefig(path, dpi=145, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', nargs='+', type=int, default=[101, 102, 103])
    args = parser.parse_args()
    results = collect(ROOT, args.seeds)
    output = ROOT / 'wiki-study' / 'diagnostics'
    if args.seeds != [101, 102, 103]:
        output = output / ('seeds-' + '-'.join(map(str, args.seeds)))
    output.mkdir(parents=True, exist_ok=True)
    plot(results, args.seeds, output / 'selection-curves.png')
    (output / 'audit.json').write_text(json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False))
    for key, value in results.items():
        if key.endswith('_totals'):
            print(key, value)
    print('Verified deployment results', results['deployment_checks'])
    print('Final selection means', {name: row['mean'][-1] for name, row in results['selection_curves'].items()})
