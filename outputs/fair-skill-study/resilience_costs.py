"""Offline readout ledger. --check previews a running study. --write requires a complete audit."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
ARMS = ('max_only', 'hold_one_out')
BLOCKS = {'forward': (501, 601), 'mechanism': (501, 601), 'confirm': (701, 801)}
READOUT = ('fair-forward-readout', 'fair-confirm-readout')
TRAINING = {f'fair-{s}-{k}':s for s in ('forward','confirm') for k in ('common','skill','native')}
TRAINING['fair-mechanism'] = 'mechanism'
DRAFTS = {f'{f}/{d}.json' for f,d in product(('tsp', 'cvrp', 'bp'), ('1', '2'))}


def read(path):
    return json.loads(path.read_bytes())


def digest(obj, shared=False):
    # assess.digest uses compact JSON for text IDs. fair_shared.digest seeds the code draws.
    sep = None if shared else (',', ':')
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=sep).encode()).hexdigest()


def guard(root):
    if shutil.disk_usage(root).free <= 40 * 2**30:
        raise SystemExit('Below the disk reserve.')


def plans(root, checks):
    """Reconstruct all tags independent of ledger order and existing record files."""
    old, new, texts = {}, defaultdict(set), {}
    for source, blocks in BLOCKS.items():
        archive, out = root / (source + '-study'), root / 'resilience-study'
        original = 'confirm' if source == 'confirm' else 'forward'
        ns = f'fair-{original}-readout'
        lock = read(archive / 'locked.json')
        panels = read(root / (original + '-study/locked.json'))['panels']
        for first, is_new in product(blocks, (False, True)):
            folder = (out / source if is_new else archive) / f'cohort-{first}'
            f = read(folder / 'frozen.json')
            docs, plan = f['docs'], f['plan']
            if (digest([plan, docs]) != f['signature'] or plan['panel_sha'] != panels[folder.name]
                    or digest(read(folder / 'instances.json')) != plan['panel_sha']):
                checks['freeze_mismatch'] += 1
            if is_new:
                if (plan['rule'] != sha256((root / 'resilience.py').read_bytes()).hexdigest()
                        or plan['plan'] != sha256((out / 'plan.md').read_bytes()).hexdigest()):
                    checks['new_rule_changed'] += 1
                for s in range(first, first + 3):
                    path = archive / f'seed-{s}' / ('' if source == 'mechanism' else 'set') / 'state.json'
                    if sha256(path.read_bytes()).hexdigest() != plan['state'][str(s)]:
                        checks['candidate_state_changed'] += 1
            elif plan['lock'] != digest(lock):
                checks['prior_lock_mismatch'] += 1
            scores = read(folder / 'scores.json') if (folder / 'scores.json').is_file() else None
            if not scores:
                checks['pending_scores' if is_new else 'missing_prior_scores'] += 1
            elif scores['signature'] != f['signature'] or scores['panel_hash'] != plan['panel_sha']:
                checks['score_lock_mismatch'] += 1
            arms = ARMS if is_new else (('mechanism',) if source == 'mechanism'
                                        else ('initial', 'native', 'set', 'individual'))
            if set(docs) != set(arms):
                checks['arm_mismatch'] += 1
            for arm, seed in product(arms, range(first, first + 3)):
                trio, expected = docs[arm][str(seed)], []
                if len(trio) != 3:
                    checks['wrong_trio_size'] += 1
                for j, r in product(range(3), (1, 2, 3)):
                    text = trio[j]
                    sha = digest(text)
                    tag = f'{ns}/{seed}/{j}/{r}/{sha[:24]}'
                    if texts.setdefault(tag, text) != text:
                        checks['tag_collision'] += 1
                    if is_new:
                        new[tag].add((source, arm))
                    else:
                        old.setdefault(tag, source)  # forward precedes mechanism on shared draws
                    expected.append((tag, sha, seed, arm, j, r))
                if scores:
                    rows = scores['results'][arm][str(seed)]
                    found = [(r['tag'], r['skill_sha'], r['seed'], r['method'], r['slot'], r['rep'])
                             for r in rows]
                    if sorted(found) != sorted(expected):
                        checks['draw_tag_mismatch'] += 1
    return old, new, texts


def totals(c):
    return dict(calls=c['calls'], input_tokens=c['input_tokens'], output_tokens=c['output_tokens'],
                tokens=c['input_tokens']+c['output_tokens'])


def audit(root=ROOT):
    guard(root)
    checks = Counter()
    old, new, texts = plans(root, checks)
    extra = new.keys() - old.keys()
    seen, booked, done, by_tag = set(), defaultdict(Counter), set(), defaultdict(Counter)
    ledger = root / 'usage.jsonl'
    snapshot = ledger.stat().st_size
    with ledger.open('rb') as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                checks['incomplete_ledger_line'] += 1
                continue
            path = row['path']
            if path in seen:
                checks['duplicate_ledger_paths'] += 1
                continue
            seen.add(path)
            i, o = row['input_tokens'], row['output_tokens']
            delta = Counter(calls=1, input_tokens=i, output_tokens=o)
            booked['all'] += delta
            ns = path.split('/')[1]
            if ns not in READOUT:
                if ns in TRAINING:
                    booked[TRAINING[ns]] += delta
                continue
            tag, sep, tail = path.removeprefix('calls/').partition('/inner/')
            if tag not in texts or not sep or tail not in DRAFTS:
                checks['unknown_readout_path'] += 1
                continue
            if row['kind'] != 'heuristic':
                checks['readout_kind_mismatch'] += 1
            by_tag[tag] += delta
            booked[old.get(tag, 'resilience')] += delta
            if not (root / path).is_file():
                checks['readout_cache_missing'] += 1
                continue
            call = read(root / path)
            use = call['completion']['usage']
            if (use['prompt_tokens'], use['completion_tokens'], use.get('total_tokens', i+o)) != (i, o, i+o):
                checks['cache_ledger_token_mismatch'] += 1
            expected_seed = int(digest(tag.split('/')[:4] + tail[:-5].split('/'), shared=True)[:7], 16)
            if call['request']['seed'] != expected_seed:
                checks['unpaired_readout_seed'] += 1
    for ns in READOUT:
        checks['cache_without_ledger'] += sum(p.relative_to(root).as_posix() not in seen
                                                for p in (root/'calls'/ns).rglob('*.json'))
    for tag, text in texts.items():
        path = root / 'records' / (tag + '.json')
        if not path.is_file():
            checks['pending_records' if tag in extra else 'missing_prior_records'] += 1
            continue
        r = read(path)
        if ((r['tag'], r['skill'], r['mode']) != (tag, text, 'sequential')
                or r['signature'] != digest([tag, text, 'sequential'], shared=True)):
            checks['record_mismatch'] += 1
        elif by_tag[tag]['calls'] == 6:
            done.add(tag)
    for source in ('forward', 'confirm'):
        saved = read(root / (source+'-study/costs.json'))
        for key, counts in [('total', booked[source]),
                            ('readout', sum((by_tag[t] for t in old if old[t]==source), Counter()))]:
            if not saved['complete'] or any(saved['physical'][key][k] != v for k,v in totals(counts).items()):
                checks['historical_summary_mismatch'] += 1
    if snapshot != ledger.stat().st_size:
        checks['ledger_advanced'] += 1

    def group(tags, unique=True):
        pool = set(tags) if unique else list(tags)
        cost = sum((by_tag[t] for t in pool), Counter())
        return dict(tags=len(pool), expected_calls=6*len(pool), completed_tags=sum(t in done for t in pool),
                    remaining_calls=6*len(pool)-cost['calls'], **totals(cost))

    checks['missing_prior_calls'] = group(old)['remaining_calls']
    checks['pending_new_calls'] = group(extra)['remaining_calls']
    if len(extra) != 105:
        checks['unexpected_increment'] += 1
    arm_tags = {arm:{t for t,v in new.items() if any(a==arm for _,a in v)} for arm in ARMS}
    a, b = (arm_tags[k] & extra for k in ARMS)
    return dict(complete=not any(checks.values()), differences_or_pending=dict(+checks),
                old_readout=group(old), choices_union=group(new), reused=group(new.keys() & old.keys()),
                incremental=group(extra), disjoint_increment=dict(max_only_exclusive=group(a-b),
                    hold_one_out_exclusive=group(b-a), shared=group(a&b)),
                logical_by_choice={k:dict(across_three_searches=group(
                    (t for t in tags for _,arm in new[t] if arm==k), unique=False),
                    unique_readout=group(tags), new_if_run_alone=group(tags & extra))
                                   for k,tags in arm_tags.items()},
                incremental_by_source={s:group(t for t in extra if any(z==s for z,_ in new[t])) for s in BLOCKS},
                historical_physical={s:totals(booked[s]) for s in BLOCKS},
                ledger_before_increment=totals(booked['all'] - booked['resilience']), ledger_all=totals(booked['all']),
                notes=['Physical counts use unique ledger paths. Calls that left no ledger entry cannot be billed here.',
                       'Both choices reuse archived training. Only new readout calls count toward incremental.',
                       'Across-three-searches counts each archived search separately, including the shared forward and mechanism draws.',
                       'Choice and source groups can overlap. The three disjoint groups sum to incremental.',
                       'Ledger totals cover the full workspace ledger, including unrelated work. No currency estimate.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument('--check', action='store_true', help='Preview the audit without writing.')
    opts.add_argument('--write', action='store_true', help='Write only resilience-study/costs.json if complete.')
    args = parser.parse_args()
    data = audit()
    print(json.dumps(data, indent=2))
    if args.write:
        if not data['complete']:
            raise SystemExit('Incomplete audit. No report written.')
        guard(ROOT)
        (ROOT/'resilience-study/costs.json').write_text(json.dumps(data,indent=2)+'\n')


if __name__ == '__main__':
    main()
