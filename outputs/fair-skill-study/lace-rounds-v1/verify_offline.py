"""Run python3 -B verify_offline.py in the unpacked study. Standard library only.

Checks the packaged records, hashes and score calculations. No model requests,
generated programs, original repositories or network access are needed. The
archive cannot establish what a provider actually ran or independently verify
the external SkillOpt trainer, token ledger or raw heuristic execution.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path
from statistics import fmean, stdev
import json
import math
import re

ROOT = Path(__file__).resolve().parent
NS = 'lace-rounds-v1'
SEEDS = ('701', '702', '703', '801', '802', '803')
SEARCH = ('original', 'LR', 'SYN', 'joint')
ARMS = ('initial', 'native') + SEARCH
FAMILIES = ('tsp', 'cvrp', 'bp')
SLOTS = {'LR': [[1, 0], [3, 0], [5, 0]], 'SYN': [[1, 1], [4, 1], [5, 2]]}
S = range(3)
TOL = 1e-8
# Pre-readout anchors. NATIVE_TEXTS is digest({str(seed): [skill0, skill1, skill2]})
# of the 18 chain exports after checking their file hashes against training-lock.
# Cost tuples count archived successful requests and reported input/output tokens.
LOCK_SHA = 'ea6a4916cc3d6085c4f2c3f59d972c09125edf3cda89dcb1520f4442393e8e86'
NATIVE_TEXTS = '16358ead0e4e27c2d57086234ecd964d8427ac314e36979534cf5e1d3c3cf3a5'
ARCHIVE_USAGE = {'initial': (108, 80348, 19719), 'native': (2602, 7314753, 856054),
                 'original': (1386, 1262449, 288317)}


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def hashed(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode()).hexdigest()


def match(actual, expected, label):
    """Compare JSON-shaped structures without silently ignoring missing rows."""
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys(), (label, actual.keys() ^ expected.keys())
        for k, v in expected.items():
            match(actual[k], v, f'{label}/{k}')
    elif isinstance(expected, list):
        assert len(actual) == len(expected), label
        for j, v in enumerate(expected):
            match(actual[j], v, f'{label}/{j}')
    elif isinstance(expected, float):
        assert math.isclose(actual, expected, rel_tol=0, abs_tol=TOL), (label, actual, expected)
    else:
        assert actual == expected, (label, actual, expected)


def check_inputs(lock, deck, frozen, saved):
    assert lock['name'] == NS and lock['slots'] == SLOTS
    assert list(map(str, lock['seeds'])) == list(SEEDS)
    assert lock['model'] == 'CS/DeepSeek-V4-Flash-FP8'
    assert frozen['train'] == hashed('training-lock.json') == LOCK_SHA
    assert saved['frozen'] == hashed('frozen.json')
    for fn in ('study.py', 'plan.md'):
        assert lock['source'][NS + '/' + fn] == hashed(fn), fn
    for fn in ('holdout.py', 'analyze_rounds.py'):
        assert frozen['code'][fn] == hashed(fn), fn
    assert digest(deck) == lock['cases'] and deck['checked'] >= 2544
    assert len(deck['cases']) == 120 and len(saved['ids']) == 120
    groups = [('uniform', 'clustered'), ('normal-capacity', 'tight-capacity'),
              ('small-items', 'larger-items')]
    sizes = [(20, 36), (17, 29), (40, 64)]  # CVRP includes depot.
    fingerprints = set()
    for idx, case in enumerate(deck['cases']):
        j, i = divmod(idx, 40)
        family, size = FAMILIES[j], (i % 4) // 2
        assert case['family'] == family and case['size'] == size
        assert case['group'] == groups[j][i % 2]
        assert len(case['items' if j == 2 else 'coordinates']) == sizes[j][size]
        assert case['id'] == saved['ids'][idx] == f'multi-{family}-{i+1:02d}'
        assert case['seed'] == int(digest([NS + '/blind-dec13-2026', family, i])[:12], 16)
        fields = (('coordinates',), ('depot', 'coordinates', 'demands', 'capacity'),
                  ('capacity', 'items'))[j]
        fingerprints.add(digest([family] + [case[field] for field in fields]))
    assert len(fingerprints) == 120


def training_scores(m):
    """For each case the min is 4*robust - 3*mean, and min+max is 2*mean.
    The selector averages all eight assignments. Per-case order is immaterial.
    """
    pairs = []
    for name, robust, n in [('design_both', 'robust_d', 84), ('selection', 'robust_s', 36)]:
        assert len(m[name]) == len(m[robust]) == n
        for mean, lower in zip(m[name], m[robust]):
            radius = 4 * (mean - lower)
            assert radius >= -TOL and mean - radius >= -100 - TOL
            pairs.append((mean - radius, mean + radius))
    match(m['individual'], (fmean(m['robust_d']) + fmean(m['robust_s'])) / 2, m['id'])
    for j, family in enumerate(FAMILIES):
        match(m['noise'][family], fmean(b-a for a, b in pairs[j:84:3]), 'training noise')
        assert abs(fmean(m['means'][family]) - fmean(m['design_both'][j::3])) <= .000501
    return pairs


@lru_cache(maxsize=32768)
def swapped(triple):
    total = 0.
    for bits in product((0, 1), repeat=3):
        shown = [triple[i][bits[i]] for i in S]
        cut = max(shown) - 1e-9
        other = [triple[i][1-bits[i]] for i in S if shown[i] >= cut]
        total += sum(other) / len(other)
    return total / 8


def team_merit(team, members, pairs):
    bad = sum(any(a <= -100 + TOL for a, b in pairs[m][:84]) for m in team)
    transfer = [swapped(row) for row in zip(*(pairs[m] for m in team))]
    robust = [fmean(map(max, zip(*(members[m][field] for m in team))))
              for field in ('robust_d', 'robust_s')]
    return bad, fmean(robust + [fmean(transfer[:84]), fmean(transfer[84:])])


def check_parents(m, j, old, members, pairs):
    op, parents = m['operator'], m['parents']
    assert set(parents) <= set(old)
    assert len(set(parents)) == len(parents) == {'LR': 1, 'LS': 1, 'SYN': 2, 'CS': 3}[op]
    if op == 'LS':
        def strength(mid):
            rivals = [o for o in old if o != mid]
            wins = sum(pairs[mid][i][0] - max(pairs[o][i][1] for o in rivals) > 1e-9
                       for i in range(84))
            return wins, members[mid]['individual']
        assert parents == [sorted(old, key=strength, reverse=True)[int(j == 2)]]
    elif op == 'CS':
        assert parents == old
    elif op == 'SYN':
        def rank(mid):
            scores = members[mid]['design_both']
            return sum(1 if b-a > 1e-9 else .5 if abs(a-b) <= 1e-9 else 0
                       for o in old if o != mid for a,b in zip(scores,members[o]['design_both']))
        assert rank(parents[0]) <= rank(parents[1])


def audit_history(seed, arm, path, starts, counted, requests):
    log = read(path)
    assert (log['seed'], log['arm']) == (int(seed), arm)
    ms = {m['id']: m for m in log['members']}
    ordered = [f's{i:02d}' for i in range(1, 19)]
    assert list(ms) == ordered and len(log['members']) == 18 and len(log['rounds']) == 6
    assert set(log['requests']) == set(ordered[3:])
    assert [ms[m]['skill'] for m in ordered[:3]] == starts
    pairs = {mid: training_scores(m) for mid, m in ms.items()}
    previous, curve = [], []
    for g, step in enumerate(log['rounds']):
        batch = ordered[3*g:3*g+3]
        selected = step['ids']
        pool = {}
        for mid in previous + batch:
            pool.setdefault(ms[mid]['skill'], mid)
        combinations_here = list(combinations(pool.values(), 3))
        assert tuple(selected) in combinations_here, (seed, arm, g, selected)
        values = {ids: team_merit(ids, ms, pairs) for ids in combinations_here}
        bad, merit = values[tuple(selected)]
        # Near-exact objective ties may depend on roundoff in the original NumPy reductions.
        assert all(b > bad or (b == bad and v <= merit + TOL) for b, v in values.values())
        match(step['merit'], merit, 'selection objective')
        assert step['invalid'] == sum(x <= -100 + TOL for m in selected for pair in pairs[m] for x in pair)
        for metric, field in [('selection', 'selection'), ('design', 'design_both')]:
            score = fmean(map(max, zip(*(ms[m][field] for m in selected))))
            match(step[metric], score, metric)
            if metric == 'selection':
                curve.append(score)
        ops, novel = [], []
        for j, mid in enumerate(batch):
            m = ms[mid]
            prefix = f'fair-confirm-skill/{seed}/{mid}'
            new = f'{NS}/{seed}/{mid}/d{digest(m["skill"])[:26]}'
            tags = m['tags']
            assert m['eval_tag'] == tags[0]
            if not g:
                assert tags == [f'fair-confirm-common/{seed}/initial/{j}', prefix+'/b']
                assert m['operator'] == 'initial' and m['parents'] == []
                continue
            assert tags in [[p+'/a', p+'/b'] for p in (prefix, new)]
            req = log['requests'][mid]
            assert req == prefix+'/propose' or re.fullmatch(f'{NS}/{seed}/{mid}/p[0-9a-f]{{26}}/propose', req)
            if arm == 'original':
                assert req == prefix+'/propose' and tags[0].startswith(prefix+'/')
            if req.startswith(NS+'/'):
                requests.add(req)
            for tag in tags:
                if tag.startswith(NS+'/'):
                    requests.update(f'{tag}/inner/{f}/{d}' for f in FAMILIES for d in (1, 2))
            op = 'LS' if j == 0 or (j == 2 and g % 2 == 0) else 'CS'
            for special, slots in SLOTS.items():
                if arm in (special, 'joint') and [g, j] in slots:
                    op = special
                    assert req.startswith(NS+'/')
            assert m['operator'] == op
            check_parents(m, j, previous, ms, pairs)
            ops.append(op)
            novel.append(m['skill'] not in [ms[k]['skill'] for k in previous])
            ctr = counted.setdefault(op, Counter(attempts=0, novel=0, in_round=0, at_end=0))
            ctr.update(attempts=1, novel=int(novel[-1]), in_round=int(mid in selected),
                       at_end=int(mid in log['rounds'][-1]['ids']))
        if g:
            assert ops == step['ops'] and novel == step['new']
            assert step['accepted'] == [ms[m]['operator'] for m in batch if m in selected]
        previous = selected
    return {k: ms[k]['skill'] for k in previous}, curve


def check_teams(lock, frozen, saved):
    assert set(frozen['teams']) == set(SEEDS)
    assert set(frozen['history']) == {s+'/'+a for s in SEEDS for a in SEARCH}
    assert digest({s: frozen['teams'][s]['texts']['native'] for s in SEEDS}) == NATIVE_TEXTS
    jobs, requests = set(), set()
    curves = {a: [] for a in SEARCH}
    counts = {a: {} for a in SEARCH}
    for seed in SEEDS:
        q = frozen['teams'][seed]
        starts = q['texts']['initial']
        assert len(set(starts)) == 3 and digest(starts) == lock['initial']
        assert set(q['texts']) == set(q['tags']) == set(ARMS)
        assert set(q['ids']) == set(SEARCH)
        reused = {}
        for arm in SEARCH:
            path = f'history/{seed}/{arm}/g5.json'
            assert hashed(path) == frozen['history'][seed+'/'+arm]
            winners, curve = audit_history(seed, arm, path, starts, counts[arm], requests)
            records = read(path)['members']
            for m in records:
                # A reused evaluation may have different proposal parents, never different scores.
                data = {k:v for k,v in m.items() if k not in ('parents', 'operator')}
                assert reused.setdefault(m['eval_tag'], data) == data
            curves[arm].append(curve)
            options = [p for p in permutations(winners) if all(
                starts[i] not in winners.values() or winners[p[i]] == starts[i] for i in S)]
            if arm == 'original':
                cfg = dict(seed=int(seed), arm='fair-confirm-skill', common='fair-confirm-common',
                           starters=starts, protocol='paired-v1', rounds=5)
                export = dict(config=cfg, docs=[m for mid in winners for m in records if m['id'] == mid])
                actual = sha256(json.dumps(export, indent=2).encode()).hexdigest()
                assert actual == lock['source'][f'confirm-study/seed-{seed}/set/final.json']
                best = options[0]
            else:
                best = max(options, key=lambda p: sum(winners[p[i]] == q['texts']['original'][i] for i in S))
            assert q['ids'][arm] == list(best)
            assert q['texts'][arm] == [winners[m] for m in best]
        for arm in ARMS:
            assert len(q['texts'][arm]) == len(q['tags'][arm]) == 3
            for slot, text in enumerate(q['texts'][arm]):
                tags = [f'{NS}-test/{seed}/{slot}/{r}/{digest(text)[:24]}' for r in (1, 2, 3)]
                assert tags == q['tags'][arm][slot]
                jobs.update(tags)
    assert jobs == set(frozen['jobs']) == set(saved['rows']) and len(jobs) == len(frozen['jobs'])
    # The provider seed parameters are derivable, not independent evidence of provider behavior.
    schedule = product([NS+'-test'], SEEDS, '012', '123', FAMILIES, '12')
    rng = {int(sha256(json.dumps(x).encode()).hexdigest()[:7], 16) for x in schedule}
    assert len(rng) == 324
    programs = {}
    for key, row in saved['rows'].items():
        assert len(row['scores']) == 120
        assert all(math.isfinite(x) and x >= -100 for x in row['scores'])
        assert set(row['code']) == set(FAMILIES)
        assert all(re.fullmatch('[0-9a-f]{64}', h) for h in row['code'].values())
        for j,f in enumerate(FAMILIES):
            part = row['scores'][40*j:40*(j+1)]
            assert programs.setdefault((f,row['code'][f]), part) == part
        invalid = [c for c, v in zip(saved['ids'], row['scores']) if v == -100]
        assert [e['case'] for e in row['errors']] == invalid, key
    computed_curves = {a: {'runs': rows, 'mean': list(map(fmean, zip(*rows))),
                           'sd': list(map(stdev, zip(*rows)))} for a, rows in curves.items()}
    return counts, computed_curves, len(requests)


def metrics(rows, split=None):
    """Compute scores from scratch in case-major order; split by alternating groups of four."""
    cases = [i for i in range(120) if split is None or (i % 8 >= 4) == split]
    scores = [[[source[i] for source in member] for member in rows] for i in cases]
    average = [[fmean(x) for x in item] for item in scores]
    winners = [max(a) for a in average]
    u, single = fmean(winners), max(map(fmean, zip(*average)))
    d = dict(U=u, best_single=single, global_gain=u-single,
             invalid=sum(value == -100 for item in scores for x in item for value in x),
             worst20=fmean(sorted(winners)[:len(winners)//5]))
    fixed, held, static = [], [], []
    for j, family in enumerate(FAMILIES):
        group = [k for k, i in enumerate(cases) if i // 40 == j]
        d[family] = fmean(winners[k] for k in group)
        fixed.append(max(fmean(average[k][m] for k in group) for m in S))
        for r, a, b in [(0, 1, 2), (1, 0, 2), (2, 0, 1)]:
            inference = [[(trial[a]+trial[b])/2 for trial in scores[k]] for k in group]
            across = list(map(fmean, zip(*inference)))
            for k, local in zip(group, inference):
                for vals, dest in ((across, static), (local, held)):
                    cut = max(vals) - 1e-9
                    dest.append(fmean(scores[k][m][r] for m in S if vals[m] >= cut))
    d.update(fixed=fmean(fixed), within=u-fmean(fixed), absolute=fmean(held),
             fixed_3rd=fmean(static), redraw=fmean(held)-fmean(static))
    return d


def differences(by):
    pairs = {f'{a}-{b}': ([a], [b]) for a in SEARCH for b in ('initial', 'native', 'original') if a != b}
    pairs.update(LR_main=(['joint', 'LR'], ['original', 'SYN']),
                 SYN_main=(['joint', 'SYN'], ['original', 'LR']),
                 interaction=(['joint', 'original'], ['LR', 'SYN']))
    contrasts = {}
    for key, (high, low) in pairs.items():
        combine = sum if key == 'interaction' else fmean
        contrasts[key] = {}
        for metric in by[SEEDS[0]]['initial']:
            def arm_value(seed, group):
                return combine(by[seed][a][metric] for a in group)
            delta = [arm_value(seed, high) - arm_value(seed, low) for seed in SEEDS]
            mu = fmean(delta)
            half = 2.57058184 * stdev(delta) / math.sqrt(6)
            wtl = [sum(v > 1e-9 for v in delta), sum(abs(v) <= 1e-9 for v in delta),
                   sum(v < -1e-9 for v in delta)]
            contrasts[key][metric] = dict(diff=mu, block=[fmean(delta[:3]), fmean(delta[3:])],
                paired95=[mu-half, mu+half], wtl=wtl, values=delta,
                loo=[fmean(delta[:j]+delta[j+1:]) for j in range(6)])
    return contrasts


def check_results(frozen, saved, results):
    for split in (None, 0, 1):
        by = {}
        for s in SEEDS:
            by[s] = {}
            for a in ARMS:
                runs = [[saved['rows'][tag]['scores'] for tag in slot] for slot in frozen['teams'][s]['tags'][a]]
                by[s][a] = metrics(runs, split)
        means = {a: {k: fmean(by[s][a][k] for s in SEEDS) for k in by[SEEDS[0]][a]} for a in ARMS}
        if split is None:
            match(results['by_seed'], by, 'seed')
            match(results['means'], means, 'means')
            match(results['contrasts'], differences(by), 'contrasts')
        else:
            match(results['case_halves'][str(split)], means, f'half {split}')


def check_costs(costs, n_train, n_jobs):
    physical = costs['new_physical']
    assert physical[NS]['calls'] == n_train <= 3510
    assert physical[NS+'-test']['calls'] == 6*n_jobs <= 1944
    all_costs = list(physical.values())
    for a in ARMS:
        method = costs['per_method_including_shared'][a]
        assert method['test']['calls'] == 324
        if a in ARCHIVE_USAGE:
            assert tuple(method['train'][k] for k in ('calls','inputs','outputs')) == ARCHIVE_USAGE[a]
        if a != 'native':
            assert method['train']['calls'] == (108 if a == 'initial' else 1386)
        all_costs.extend(method.values())
    for row in all_costs:
        assert all(isinstance(v, int) and v >= 0 for v in row.values())
        assert row['tokens'] == row['inputs'] + row['outputs']


def main():
    if not __debug__:
        raise RuntimeError('Run without -O, verification uses assertions.')
    lock, deck, frozen, saved, results, costs = [read(f+'.json') for f in
        ('training-lock', 'instances', 'frozen', 'scores', 'results', 'costs')]
    check_inputs(lock, deck, frozen, saved)
    counts, curves, total = check_teams(lock, frozen, saved)
    match(results['operators'], counts, 'operators')
    match(results['curves'], curves, 'curves')
    check_results(frozen, saved, results)
    check_costs(costs, total, len(saved['rows']))
    print('PASS: 24 Skill-S trajectories, 360 proposals, 36 method/seed rows, 120 holdout cases.')
    print('Verified outcomes, paired contrasts, training curves, slot assignments and call counts.')
    print('Internal consistency only. Neither model execution nor the provider ledger was replayed.')


if __name__ == '__main__':
    main()
