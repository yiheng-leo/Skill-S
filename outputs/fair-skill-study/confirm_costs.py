"""Offline accounting for the locked confirm study. --check previews partial data without writing."""
import argparse
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
import re
import shutil
import sys

sys.dont_write_bytecode = True
from cost_audit import cached_tokens, digest, read, totals  # pure JSON helpers only

ROOT = Path(__file__).resolve().parent
SEEDS = (701, 702, 703, 801, 802, 803)
METHODS = ('initial', 'native', 'set', 'individual')
TRAINING = {'common': METHODS, 'native': ('native',), 'skill': ('set', 'individual')}
PREFIX = 'calls/fair-confirm-'
DRAWS = tuple(product(range(3), range(1, 4)))
OPT = re.compile(r'chain-[012]/optimizer/(?:fast-[1-8]/(?:analyst|merge|ranking)'
                 r'|slow-[2-4]/(?:slow_update|meta_skill))-[0-9a-f]{64}\.json')


def guard(root):
    if shutil.disk_usage(root).free < 40 * 1024**3:
        raise SystemExit('Below the 40 GiB floor. No report written.')


def expected(base, checks):
    """Derive readout ownership from frozen texts before scoring, then check the score tags."""
    lock = read(base / 'locked.json')
    if lock['seeds'] != list(SEEDS):
        checks['invalid_seed_plan'] += 1
    users, tags, paths = defaultdict(set), set(), set()
    for first in SEEDS[::3]:
        cohort = base / f'cohort-{first}'
        if not (cohort / 'frozen.json').is_file():
            checks['pending_freezes'] += 1
            continue
        frozen = read(cohort / 'frozen.json')
        docs, plan = frozen['docs'], frozen['plan']
        if (digest([plan, docs]) != frozen['signature'] or plan['lock'] != digest(lock)
                or plan['panel_sha'] != lock['panels'][cohort.name]
                or plan['panel_sha'] != digest(read(cohort / 'instances.json'))):
            checks['invalid_freeze'] += 1
        scores = read(cohort / 'scores.json') if (cohort / 'scores.json').is_file() else None
        if not scores:
            checks['pending_scores'] += 1
        elif scores['signature'] != frozen['signature'] or scores['panel_hash'] != plan['panel_sha']:
            checks['invalid_scores'] += 1
        for m, seed in product(METHODS, range(first, first+3)):
            texts = docs[m][str(seed)]
            wanted = []
            for j, rep in DRAWS:
                sha = digest(texts[j])
                tag = f'fair-confirm-readout/{seed}/{j}/{rep}/{sha[:24]}'
                users[tag].add(m)
                wanted.append((j, rep, tag, sha, m, seed))
            if scores:
                rows = scores['results'][m][str(seed)]
                if sorted((r['slot'], r['rep'], r['tag'], r['skill_sha'], r['method'], r['seed'])
                          for r in rows) != wanted:
                    checks['invalid_draws'] += 1
    tags.update(users)
    for seed in SEEDS:
        folder = base / f'seed-{seed}'
        ns = f'fair-confirm-skill/{seed}'
        planned = []
        for n in range(1, 19):
            key = f'{ns}/s{n:02d}'
            first = f'fair-confirm-common/{seed}/initial/{n-1}' if n <= 3 else key + '/a'
            planned.append([first, key + '/b'])
            tags.update(planned[-1])
            if n > 3:
                paths.add('calls/' + key + '/propose.json')
        if not (folder / 'set/final.json').is_file():
            checks['pending_sets'] += 1
        else:
            state = read(folder / 'set/state.json')
            if [m['tags'] for m in state['members']] != planned or len(state['history']) != 36:
                checks['incorrect_set_schedule'] += 1
        for j in range(3):
            chain = folder / f'chain-{j}'
            if not (chain / 'final.json').is_file():
                checks['pending_chains'] += 1
                continue
            seen = [read(p)['cache_tag'] for p in (chain / 'members').glob('*.json')]
            valid = {planned[j][0]} | {f'fair-confirm-native/{seed}/chain-{j}/{stage}-{k}'
                    for stage, steps in [('fast', range(1, 9)), ('slow', range(2, 5))] for k in steps}
            if (len(read(chain / 'history.json')) != 12 or planned[j][0] not in seen
                    or len(seen) != len(set(seen)) or not set(seen) <= valid):
                checks['incorrect_native_schedule'] += 1
            tags.update(seen)
    paths.update(f'calls/{t}/inner/{f}/{d}.json'
                 for t, f, d in product(tags, ('tsp', 'cvrp', 'bp'), (1, 2)))
    return users, paths


def summarize(book):
    physical = {k: book[k] for k in (*TRAINING, 'readout')}
    physical['training'] = sum((book[n] for n in TRAINING), Counter())
    physical['total'] = physical['training'] + physical['readout']
    methods = {}
    for m in METHODS:
        train = sum((book[n] for n in TRAINING if m in TRAINING[n]), Counter())
        test = book['test', m]
        methods[m] = dict(training=totals(train), test=totals(test), total=totals(train + test))
    return dict(physical={k: totals(v) for k, v in physical.items()}, methods=methods)


def audit(root=ROOT):
    guard(root)
    checks = Counter()
    owners, planned = expected(root / 'confirm-study', checks)
    seen, actual = set(), set()
    books = {s: defaultdict(Counter) for s in SEEDS}
    ledger = root / 'usage.jsonl'
    size = ledger.stat().st_size
    with ledger.open('rb') as stream:
        for line in stream:
            if b'calls/fair-confirm-' not in line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                checks['unreadable_ledger_line'] += 1
                continue
            path = row['path']
            if not path.startswith(PREFIX):
                continue
            if path in seen:
                checks['duplicate_ledger_path'] += 1
                continue
            seen.add(path)
            ns, key, rest = path[len(PREFIX):].split('/', 2)
            if (ns not in (*TRAINING, 'readout') or key not in map(str, SEEDS)
                    or '..' in rest.split('/') or not rest.endswith('.json')):
                checks['unknown_path'] += 1
                continue
            book = books[int(key)]
            kind = 'heuristic' if '/inner/' in path else 'operator'
            if row['kind'] != kind:
                checks['incorrect_call_type'] += 1
            if ns == 'native' and kind == 'operator':
                if not OPT.fullmatch(rest):
                    checks['unknown_native_operator'] += 1
            else:
                actual.add(path)
            i, o = row['input_tokens'], row['output_tokens']
            amount = Counter(calls=1, input_tokens=i, output_tokens=o)
            amount[kind] = 1
            if (root / path).is_file():
                usage = read(root / path)['completion'].get('usage') or {}
                if (usage.get('prompt_tokens'), usage.get('completion_tokens'),
                        usage.get('total_tokens', i+o)) != (i, o, i+o):
                    checks['cache_ledger_mismatch'] += 1
                cached = cached_tokens(usage)
                if cached is not None:
                    if not 0 <= cached <= i:
                        checks['invalid_cached_input'] += 1
                    amount.update(cache_known=1, cached=cached)
            book[ns] += amount
            if ns == 'readout':
                tag = path.removeprefix('calls/').split('/inner/')[0]
                if tag not in owners:
                    checks['unassigned_readout'] += 1
                for m in owners.get(tag, ()):
                    book['test', m] += amount
    files = {p.relative_to(root).as_posix() for p in (root / 'calls').glob('fair-confirm-*/**/*.json')}
    checks['ledger_without_cache'] = len(seen - files)
    checks['cache_without_ledger'] = len(files - seen)
    checks['missing_scheduled_calls'] = len(planned - actual)
    # Members of a native chain in progress are not yet final.
    checks['unscheduled_or_pending_native'] = len(actual - planned)
    if ledger.stat().st_size != size:
        checks['ledger_advanced'] += 1
    all_rows = defaultdict(Counter)
    for book in books.values():
        for key, val in book.items():
            all_rows[key] += val
    result = summarize(all_rows)
    if result['physical']['total']['calls'] != len(seen):
        checks['physical_count_mismatch'] += 1
    for book in books.values():
        for m in METHODS:
            if book['test', m]['heuristic'] != 54:
                checks['incomplete_readout_method_seeds'] += 1
    return dict(complete=not any(checks.values()), differences_or_pending=dict(+checks),
                cache_files=len(files), unique_ledger_paths=len(seen), **result,
                by_seed={str(s): summarize(b) for s, b in books.items()},
                notes=['Physical counts cover unique recorded fair-confirm-* paths only. Unlogged retries are unknown.',
                       'Methods show standalone logical charges and overlap. All pay common starts. Set and individual share all training.',
                       'Readout is charged fully to each user of an identical text at the same seed, slot and replicate.',
                       '36 training opportunities per trained method and seed differ from calls. Reused native candidates cost no new drafts.',
                       'Native optimizer requests vary. They are checked against cache and path format, not a fixed count.',
                       'Null cached input denotes incomplete usage detail. No currency cost is inferred.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Print preview and never write a report.')
    args = parser.parse_args()
    data = audit()
    if args.check:
        print(json.dumps({k:v for k,v in data.items() if k not in ('by_seed', 'notes')}, indent=2))
        return
    if not data['complete']:
        raise SystemExit(f"Audit pending. No report written. {data['differences_or_pending']}")
    guard(ROOT)
    target = ROOT / 'confirm-study/costs.json'
    target.write_text(json.dumps(data, indent=2) + '\n')
    print(target)


if __name__ == '__main__':
    main()
