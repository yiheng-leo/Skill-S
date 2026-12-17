"""Offline call and token accounting. Default is a preview. --write needs a complete ledger."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import product
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parent
HISTORY = (8713, 24687072, 3990892)  # unique paths, input tokens, output tokens
COMMON, NATIVE = 'fair-neutral-common', 'fair-neutral-native'
SKILLS, FREE, TEST = 'fair-neutral-skills', 'fair-free', 'fair-neutral-readout'
METHODS = ('initial', 'native', 'skills', 'individual', 'free')
BLOCKS = (301, 401)
FAMILIES = ('tsp', 'cvrp', 'bp')


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def cached_tokens(usage):
    for details in ('prompt_tokens_details', 'input_tokens_details'):
        n = (usage.get(details) or {}).get('cached_tokens')
        if isinstance(n, int):
            return n
    for name in ('prompt_cache_hit_tokens', 'cache_read_input_tokens', 'cached_tokens'):
        if isinstance(usage.get(name), int):
            return usage[name]
    return None


def totals(count):
    result = {k: count[k] for k in ('calls', 'heuristic', 'operator', 'input_tokens', 'output_tokens')}
    result['tokens'] = count['input_tokens'] + count['output_tokens']
    result['calls_with_cache_detail'] = count['cache_known']
    result['cached_input_tokens'] = count['cached'] if count['cache_known'] == count['calls'] else None
    if 0 < count['cache_known'] < count['calls']:
        result['known_cached_input_only'] = count['cached']
    return result


def deployment_owners(root, checks):
    """Assign shared, identical readouts to all methods that actually used the tag."""
    owners = defaultdict(set)
    for block in BLOCKS:
        for directory, methods in (('neutral-study', METHODS[:-1]), ('free-study', ('free',))):
            base = root / directory / f'cohort-{block}'
            if not all((base / name).exists() for name in ('frozen.json', 'scores.json', 'results.json')):
                checks['pending_readout_blocks'] += 1
                continue
            frozen, scores, result = (read(base / name) for name in
                                      ('frozen.json', 'scores.json', 'results.json'))
            if not (digest([frozen['plan'], frozen['docs']]) == frozen['signature']
                    == scores['signature'] == result['signature']
                    and scores['panel_hash'] == result['panel_sha'] == frozen['plan']['panel_sha']):
                checks['invalid_readout_locks'] += 1
            for method, seed in product(methods, range(block, block + 3)):
                rows = scores['results'][method][str(seed)]
                pairs = [(r['slot'], r['rep']) for r in rows]
                if sorted(pairs) != list(product(range(3), range(1, 4))):
                    checks['incomplete_draws'] += 1
                for r in rows:
                    j, k = r['slot'], r['rep']
                    sha = digest(frozen['docs'][method][str(seed)][j])
                    tag = f'{TEST}/{seed}/{j}/{k}/{sha[:24]}'
                    if (r['tag'], r['skill_sha'], r['method'], r['seed']) != (tag, sha, method, seed):
                        checks['invalid_draw_tags'] += 1
                    owners[tag].add(method)
    return owners


def expected_paths(root, owners, checks):
    """Reconstruct training paths from the schedule and native evaluated members, including skips."""
    tags = set(owners)
    operators = set()
    for seed in (b+i for b in BLOCKS for i in range(3)):
        for j in range(3):
            common = f'{COMMON}/{seed}/initial/{j}'
            tags.update((common, f'{SKILLS}/{seed}/s{j+1:02d}/b'))
            chain = root / 'neutral-native' / f'seed-{seed}' / f'chain-{j}'
            files = (chain / 'members').glob('*.json')
            evaluated = {read(p)['cache_tag'] for p in files}
            tags.update(evaluated)
            if not (chain / 'final.json').exists():
                checks['pending_native_chains'] += 1
                continue
            if common not in evaluated or len(evaluated) > 12 or len(read(chain / 'history.json')) != 12:
                checks['native_member_mismatch'] += 1
        for ns, directory in ((SKILLS, 'neutral-skills'), (FREE, 'free')):
            base = root / directory / f'seed-{seed}'
            if not (base / 'final.json').exists():
                checks['pending_skill_sets'] += 1
            elif len(read(base / 'state.json')['history']) != 36:
                checks['training_history_mismatch'] += 1
            for index in range(4, 19):
                key = f'{ns}/{seed}/s{index:02d}'
                tags.update((key + '/a', key + '/b'))
                operators.add('calls/' + key + '/propose.json')
    return operators | {f'calls/{tag}/inner/{f}/{d}.json'
                        for tag, f, d in product(tags, FAMILIES, (1, 2))}


def audit(root=ROOT):
    checks = Counter()
    owners = deployment_owners(root, checks)
    expected = expected_paths(root, owners, checks)
    accounts = defaultdict(Counter)
    by_namespace = defaultdict(Counter)
    seen, current, actual = set(), set(), set()
    ledger_path = root / 'usage.jsonl'
    with ledger_path.open() as ledger:
        snapshot = ledger.readlines()
        files = {p.relative_to(root).as_posix() for p in (root / 'calls').rglob('*.json')}
        for index, line in enumerate(snapshot):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                checks['unreadable_ledger_lines'] += 1
                continue
            p = r['path']
            parts = p.split('/')
            ns, kind = parts[1], r['kind']
            inp, out = r['input_tokens'], r['output_tokens']
            value = Counter(calls=1, input_tokens=inp, output_tokens=out)
            value[kind] += 1
            if p in seen:
                accounts['duplicate_ledger_rows'] += value
                checks['duplicate_paths'] += 1
                continue
            seen.add(p)
            if p in files:
                usage = read(root / p)['completion'].get('usage') or {}
                if (usage.get('prompt_tokens'), usage.get('completion_tokens'),
                        usage.get('total_tokens', inp+out)) != (inp, out, inp+out):
                    checks['cache_ledger_token_mismatch'] += 1
                n = cached_tokens(usage)
                if n is not None:
                    value.update(cache_known=1, cached=n)
                    if not 0 <= n <= inp:
                        checks['bad_cache_token_count'] += 1
            accounts['all'] += value
            by_namespace[ns] += value
            if index < HISTORY[0]:
                accounts['historical'] += value
                continue
            current.add(p)
            accounts['current'] += value
            if ns not in (COMMON, NATIVE, SKILLS, FREE, TEST):
                accounts['development'] += value
                continue
            if ns != NATIVE or kind == 'heuristic':
                actual.add(p)
            if (kind == 'heuristic') != ('/inner/' in p):
                checks['incorrect_call_type'] += 1
            phase = 'test' if ns == TEST else 'training'
            accounts[phase] += value
            if ns == TEST:
                tag = p.removeprefix('calls/').split('/inner/')[0]
                users = owners.get(tag, set())
                if not users:
                    accounts['unassigned_test'] += value
            elif ns == COMMON:
                users = METHODS
                accounts['first_start'] += value
            elif ns == NATIVE:
                users = ('native',)
            elif ns == SKILLS:
                second = parts[3] in ('s01', 's02', 's03') and parts[4] == 'b'
                users = ('skills', 'individual', 'free') if second else ('skills', 'individual')
                if second:
                    accounts['second_start'] += value
            else:
                users = ('free',)
            for method in users:
                accounts[method, phase] += value
        if ledger.read(1):
            checks['ledger_advanced_during_audit'] = 1
    checks['ledger_without_cache'] = len(seen - files)
    checks['cache_without_ledger'] = len(files - seen)
    checks['missing_scheduled_calls'] = len(expected - actual)
    checks['unexpected_scheduled_calls'] = len(actual - expected)
    past = accounts['historical']
    if (past['calls'], past['input_tokens'], past['output_tokens']) != HISTORY:
        checks['historical_mismatch'] += 1
    if (accounts['all'] != past + accounts['current'] or accounts['current']['calls'] != len(current)
            or accounts['current'] != accounts['development'] + accounts['training'] + accounts['test']
            or sum(by_namespace.values(), Counter()) != accounts['all']):
        checks['physical_reconciliation_failure'] += 1
    methods = {}
    for method in METHODS:
        training, test = accounts[method, 'training'], accounts[method, 'test']
        methods[method] = dict(training=totals(training), test=totals(test), total=totals(training + test))
        if test['heuristic'] != 324 or test['operator']:
            checks['incomplete_test_methods'] += 1
    checks = {k: v for k, v in checks.items() if v}
    return dict(complete=not checks, differences_or_pending=checks,
                cache_files=len(files), unique_ledger_paths=len(seen),
                physical={name: totals(accounts[name]) for name in
                          ('historical', 'current', 'development', 'training', 'test', 'all',
                           'duplicate_ledger_rows', 'unassigned_test')},
                shared_training={name: totals(accounts[name]) for name in ('first_start', 'second_start')},
                methods=methods, namespaces={n: totals(v) for n, v in sorted(by_namespace.items())},
                notes=['Current = development + physical training + physical test after the first 8713 calls.',
                       'Each method pays for the first shared draws. The initial control has no optimization.',
                       'Both Skill-S variants pay for second starter draws. Individual reuses structured training.',
                       'Test cost is charged in full to each user of each identical same-slot code draw.',
                       'Partial test charges use finished readout blocks only. Method totals overlap.',
                       'Null cached tokens means no complete breakdown. Counts cover recorded responses only.'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write', action='store_true', help='Save aggregate counts only after all checks pass.')
    args = p.parse_args()
    try:
        data = audit()
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        raise SystemExit('Audit interrupted by an incomplete or invalid record. No report written.') from None
    text = json.dumps(data, indent=2)
    print(text)
    if args.write:
        if not data['complete']:
            raise SystemExit('Audit incomplete. No report written.')
        target = ROOT / 'neutral-study' / 'cost-audit.json'
        with tempfile.NamedTemporaryFile(mode='w', dir=target.parent, delete=False) as tmp:
            tmp.write(text + '\n')
        Path(tmp.name).replace(target)


if __name__ == '__main__':
    main()
