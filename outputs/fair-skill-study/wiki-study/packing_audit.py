"""Online bin-packing controls, using only the 28 training-design streams.

From this directory run python3 -B packing_audit.py. No generated source runs.
Every policy sees exactly (current_item, feasible_remaining_spaces + fresh_bin).
"""
from collections import Counter
from importlib import util
from statistics import fmean

from rollout_audit import EVALUATOR, ROOT, SEEDS, read


def choose_gap(item, bins):
    """Compress the s23 H2 hypothetical-next-item calculation into a sort."""
    candidates = []
    for i, space in enumerate(bins[:-1]):
        after = [0, *bins]
        after[i + 1] -= item
        after.sort()
        largest = max(b - a for a, b in zip(after, after[1:]))
        candidates.append((largest, space - item, i))
    return min(candidates)[-1] if candidates else 0


def as_scores(choose):
    def score(item, bins):
        winner = choose(item, bins)
        return [int(i == winner) for i in range(len(bins))]
    return score


def next_item_sweep(item, bins):
    """Independent reconstruction of the *returned* scores of 202/s23 H2."""
    out = []
    for i, space in enumerate(bins):
        caps = list(bins)
        caps[i] -= item
        waste = [min((c - x for c in caps if c >= x), default=bins[-1])
                 for x in range(1, bins[-1] + 1)]
        out.append(-(1000 * (max(waste) - min(waste)) + space - item))
    return out


def second(item, bins):
    ids = sorted(range(len(bins) - 1), key=bins.__getitem__)
    return ids[1] if len(ids) >= 2 else 0


def tiny_penalty(percent):
    def choose(item, bins):
        capacity = bins[-1]
        def key(i):
            residual = bins[i] - item
            tiny = 0 < residual * 100 < percent * capacity
            return residual + capacity * tiny
        return min(range(len(bins) - 1), key=key, default=0)
    return as_scores(choose)


def history():
    for seed in SEEDS:
        state = read(ROOT / 'skills' / f'seed-{seed}' / 'state.json')
        for m in state['members']:
            if m['operator'] == 'initial':
                continue
            assert m['operator'] in ('CS', 'LS')
            tag = f"fair-skills/{seed}/{m['id']}"
            assert m['eval_tag'] == tag
            doc = read(ROOT / 'records' / f'{tag}.json')
            assert doc['tag'] == tag and doc['skill'] == m['skill']
            for trial in doc['trials']['bp']:
                vector = trial['design']
                assert len(vector) == 28
                yield (seed, m['id'], trial['iteration']), vector


def main():
    spec = util.spec_from_file_location('trusted', EVALUATOR)
    ev = util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    cases = [c for c in read(ROOT / 'instances.json')['design'] if c['family'] == 'bp']
    assert len(cases) == 28
    print('Training streams', Counter((c['group'], len(c['items']), c['capacity']) for c in cases))
    ref = [ev.reference_cost(c) for c in cases]
    controls = {
        'Best Fit': ev.best_fit,
        'Always fresh': lambda item, bins: bins,
        'First feasible': lambda item, bins: [1] * len(bins),
        'Largest existing': lambda item, bins: [*bins[:-1], -1],
        'Second tightest': as_scores(second),
        **{f'Penalty <{k}%': tiny_penalty(k) for k in (5, 10, 15, 20, 25, 30)},
        '202/s23 H2 compressed': as_scores(choose_gap),
    }
    results = {}
    print('policy, total bins, mean score, wins ties losses vs Best Fit')
    for name, policy in controls.items():
        used = [ev.objective(c, policy) for c in cases]
        if name == 'Always fresh':
            assert used == [len(c['items']) for c in cases]
        scores = [100 * (a / b - 1) for a, b in zip(ref, used, strict=True)]
        results[name] = scores
        print(name, sum(used), round(fmean(scores), 5),
              sum(x > 0 for x in scores), scores.count(0), sum(x < 0 for x in scores))
    records = dict(history())
    assert len(records) == 364
    valid = {k: v for k, v in records.items() if -100 not in v}
    print('drafts, valid, raw mean, valid mean', len(records), len(valid),
          round(fmean(map(fmean, records.values())), 4), round(fmean(map(fmean, valid.values())), 4))
    for name in ('Best Fit', 'Always fresh'):
        print(name, 'same 28-vector', sum(v == results[name] for v in valid.values()))
    print('positive valid mean', [k for k, v in valid.items() if fmean(v) > 0])
    # Reproduce fair_shared's choice using design scores only.
    picked = [max((v, records[s, i, 2]), key=lambda x: (-x.count(-100), fmean(x)))
              for (s, i, t), v in records.items() if t == 1]
    assert len(picked) == 182
    print('After picking between two drafts', Counter(
        'failed' if -100 in v else 'always fresh' if v == results['Always fresh']
        else 'reference' if v == results['Best Fit'] else 'positive' if fmean(v) > 0
        else 'other' for v in picked))
    s23 = results['202/s23 H2 compressed']
    assert s23 == records[202, 's23', 2]
    print('s23 wins', [(c['id'], c['group'], len(c['items']), a) for c, x, a in
                       zip(cases, s23, ref, strict=True) if x > 0])
    counts = Counter()
    def verify(item, bins):
        counts['decisions'] += 1
        i = choose_gap(item, bins)
        predicted = next_item_sweep(item, bins)
        assert i == max(range(len(bins)), key=predicted.__getitem__)
        counts['two or more distinct existing spaces'] += len(set(bins[:-1])) > 1
        counts['different choice vs Best Fit on same state'] += i != bins.index(min(bins))
        return predicted
    for c in cases:
        ev.objective(c, verify)
    print('202/s23 H2 trajectory', counts)


if __name__ == '__main__':
    main()
