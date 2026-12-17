"""Training-only retrospective bounds. Run once with python3 -B packing_headroom.py.

Only the Best Fit simulation is an online rule. All other diagnostics may
inspect the full design stream. They cannot be used to score deployed methods.
Uses only the Python standard library, with no model calls or worker pool.
"""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import fmean
import json

ROOT = Path(__file__).resolve().parents[1]


def bestfit(items, cap, free=()):
    free = list(free)
    for item in items:
        space = min((s for s in free if s >= item), default=cap)
        if space < cap:
            free.remove(space)
        free.append(space - item)
    return len(free)


def branch_counts(items, cap):
    """Replace exactly one decision, keeping the same prefix and BF continuation."""
    free = []
    stats = Counter()
    base = bestfit(items, cap)
    for i, item in enumerate(items):
        choices = sorted({s for s in free if s >= item}) + [cap]
        stats[['forced', 'one_space', 'multiple_spaces'][min(len(choices) - 1, 2)]] += 1
        for space in choices[1:]:
            alternative = free.copy()
            if space < cap:
                alternative.remove(space)
            alternative.append(space - item)
            n = bestfit(items[i+1:], cap, alternative)
            kind = 'fresh' if space == cap else 'old'
            stats[kind + ('_better' if n < base else '_worse' if n > base else '_same')] += 1
        if choices[0] < cap:
            free.remove(choices[0])
        free.append(choices[0] - item)
    assert len(free) == base
    return stats


def lower_bound(items, cap):
    """Unrestricted offline lower bound. Volume, thresholds, and large pair matching."""
    bound = (sum(items) + cap - 1) // cap
    for k in range(1, cap // 2 + 1):
        # Items over cap-k each need a different bin with no room for anything >= k.
        forced = sum(x > cap-k for x in items)
        rest = sum(x for x in items if k <= x <= cap-k)
        bound = max(bound, forced + (rest + cap - 1) // cap)
    # Large items (>C/3) fit at most two per bin. If the largest cannot
    # share with the smallest, it cannot share. Otherwise an exchange
    # argument lets us pair them without reducing the number of pairs.
    large = sorted(x for x in items if x*3 > cap)
    i, j, used = 0, len(large)-1, 0
    while i <= j:
        if i < j and large[i] + large[j] <= cap:
            i += 1
        j -= 1
        used += 1
    return max(bound, used)


def anyfit_hindsight(items, cap, bound, base, limit=25000):
    """Exact minimum subject to always reusing a feasible open bin, if resolved.

    Finite suffix subset sums give the only useful thresholds. Rounding a
    remaining space down to its highest reachable sum preserves exactly which
    future subsets can enter that bin. Equal states keep only the lowest count.
    State limit -> return a conservative interval, never an unproven optimum.
    """
    if bound == base:
        return base, base, 0
    suffix = [None] * (len(items)+1)
    mask = 1
    maxmask = (1 << (cap+1)) - 1
    for i in range(len(items), -1, -1):
        if i < len(items):
            mask |= (mask << items[i]) & maxmask
        suffix[i] = [(mask & ((1 << (q+1))-1)).bit_length()-1 for q in range(cap+1)]
    states, visits = {(): 0}, 0
    for i, x in enumerate(items):
        next_states = {}
        truncate = suffix[i+1]
        for free, n in states.items():
            options = sorted({s for s in free if s >= x}) or [cap]
            for s in options:
                visits += 1
                if visits > limit:
                    return bound, base, visits
                count = n + int(s == cap)
                if count >= base:
                    continue
                pool = list(free)
                if s < cap:
                    pool.remove(s)
                pool.append(s - x)
                after = tuple(sorted(truncate[t] for t in pool if truncate[t]))
                next_states[after] = min(count, next_states.get(after, base))
        states = next_states
        if not states:
            return base, base, visits
    answer = min(states.values())
    assert bound <= answer <= base
    return answer, answer, visits


def selftest():
    # Brute-force check the compressed search against tiny examples, including
    # a case where opening early beats every rule that always reuses a bin.
    for items in [(4,4,6,6), (6,7,2,2,2,2,5), (2,7,2,3,4,5,5,2), (2,6,2,3,5,5,6,3,4)]:
        @lru_cache(None)
        def brute(i, free, allow_new):
            if i == len(items):
                return len(free)
            x = items[i]
            children = [free[:j] + (s-x,) + free[j+1:] for j, s in enumerate(free) if s >= x]
            if allow_new or not children:
                children.append(free + (10-x,))
            return min(brute(i+1, child, allow_new) for child in children)
        lower = lower_bound(items, 10)
        assert lower <= brute(0, (), True)
        lo, hi, _ = anyfit_hindsight(items, 10, lower, bestfit(items, 10))
        assert lo == hi == brute(0, (), False)


def main():
    selftest()
    data = json.loads((ROOT / 'instances.json').read_text())['design']
    cases = [c for c in data if c['family'] == 'bp']
    assert len(cases) == 28 and all(c['id'].startswith('design-bp-') for c in cases)
    rows = []
    print('id, n, item scale, BF, unrestricted LB, feasible offline, reuse LB, reuse UB, states explored')
    for case in cases:
        items, cap = case['items'], case['capacity']
        assert all(0 < x <= cap for x in items)
        base = bestfit(items, cap)
        lb = lower_bound(items, cap)
        hi = min(base, bestfit(sorted(items, reverse=True), cap))
        lo_af, hi_af, visits = anyfit_hindsight(items, cap, lb, base)
        hi = min(hi, hi_af)
        assert lb <= hi <= base and lb <= lo_af <= hi_af <= base
        print(case['id'], len(items), case['scale'], base, lb, hi, lo_af, hi_af, visits)
        rows.append(dict(base=base, lower=lb, feasible=hi, lo_af=lo_af, hi_af=hi_af,
                         group=case['group'], counts=branch_counts(items, cap)))
    assert sum(row['base'] for row in rows) == 676
    for group in ('small-items', 'larger-items', 'all'):
        match = [row for row in rows if group == 'all' or row['group'] == group]
        print(group, 'streams', len(match))
        for key in ('base', 'lower', 'feasible', 'lo_af', 'hi_af'):
            print(key, 'sum', sum(r[key] for r in match),
                  'fewer than BF', sum(r[key] < r['base'] for r in match),
                  'mean score', round(fmean(100*(r['base']/r[key]-1) for r in match), 5))
        print('exact AF', sum(r['lo_af'] == r['hi_af'] for r in match),
              'exact offline', sum(r['lower'] == r['feasible'] for r in match),
              'proven benefit of early opening', sum(r['feasible'] < r['lo_af'] for r in match))
        print('single changes', sum((r['counts'] for r in match), Counter()))
        print('at least one single-change improvement', {
            k: sum(r['counts'][k + '_better'] > 0 for r in match) for k in ('old', 'fresh')})


if __name__ == '__main__':
    main()
