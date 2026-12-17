"""Reproduce the historical observations in wiki-study/peer-method.md offline."""
from collections import Counter
from statistics import fmean

from wiki_peer import EPS, INVALID, ROOT
from wiki_train import read


def diagnose(seeds):
    totals = Counter()
    for seed in seeds:
        state = read(ROOT / 'skills' / f'seed-{seed}' / 'state.json')
        members = {m['id']: m for m in state['members']}
        for step in state['history']:
            generation = step['generation']
            if not 1 <= generation <= 10 or step['duplicate'] or not step['candidate_id']:
                continue
            candidate = members[step['candidate_id']]
            record = read(ROOT / 'records' / (candidate['eval_tag'] + '.json'))
            parents = [members[k] for k in state['rounds'][generation - 1]['retained']]
            for family, offset in [('cvrp', 1), ('bp', 2)]:
                first, second = [t['design'] for t in record['trials'][family]]
                selected = record['design'][offset::3]
                baseline = list(map(max, zip(*(m['design'][offset::3] for m in parents), strict=True)))
                assert len(first) == len(second) == len(baseline) == len(selected) == 28
                if min(first + second + baseline) <= INVALID:
                    continue
                improvement = fmean(second) > fmean(first) + EPS
                gains = [max(0, h - b) for h, b in zip(selected, baseline, strict=True)]
                if family == 'bp' and improvement:
                    totals['bp_better_draft'] += 1
                    totals['bp_any_extra_coverage'] += max(gains) > EPS
                if family != 'cvrp' or fmean(gains) < 0.5:
                    continue
                totals['cvrp_gain'] += 1
                totals['cvrp_no_draft_improvement'] += not improvement
                gain = fmean(max(0, min(h1, h2) - b)
                             for h1, h2, b in zip(first, second, baseline, strict=True))
                if gain >= 0.5:
                    totals['cvrp_both'] += 1
                    totals['cvrp_both_dropped'] += candidate['id'] not in state['rounds'][generation]['retained']
                if seed == 102 and candidate['id'] == 's19':
                    print('Seed 102, s19, CVRP, weaker-draft gain', round(gain, 2))
    return dict(totals)


if __name__ == '__main__':
    for cohort in [(101, 102, 103), (201, 202, 203)]:
        print(cohort, diagnose(cohort))
