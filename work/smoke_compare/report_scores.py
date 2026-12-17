"""Score the frozen smoke-compare portfolios. All incoming gaps are percentage points."""
import csv
import json
import math
from pathlib import Path
from statistics import fmean, pstdev

METHODS = ('Skill-S', 'AlgoEvo')
GROUPS = ('tsp_id', 'tsp_ood', 'cvrp_id', 'cvrp_ood', 'bp_transfer')
PROBLEMS = {'TSP': GROUPS[:2], 'CVRP': GROUPS[2:4], 'Bin packing': GROUPS[4:]}
NAMES = ('TSP / familiar', 'TSP / clustered', 'CVRP / familiar', 'CVRP / tighter capacity',
         'Bin packing / transfer')
NCASES = 64
REPEATS = 3
NSLOTS = 10
TOL = 1e-8


def read(path):
    return json.loads(Path(path).read_text())


def mean(values):
    values = list(values)
    if not values or any(v is None for v in values):
        return None
    return fmean(values)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def subtract(first, second):
    return None if first is None or second is None else first - second


def flatten(group_scores, group_ids):
    return [v for g in group_ids for v in group_scores[g]]


def classify(s, a):
    if s is None and a is None:
        return 'Neither scored'
    if s is None:
        return 'AlgoEvo only valid'
    if a is None:
        return 'Skill-S only valid'
    if math.isclose(s, a, abs_tol=TOL, rel_tol=0):
        return 'Tie'
    return 'Skill-S' if s < a else 'AlgoEvo'


def portfolio(profiles):
    """One mean per slot/case; missing any repeat excludes that slot from that case."""
    require(isinstance(profiles, dict) and len(profiles) == NSLOTS, 'Expected ten slots.')
    eligible = {}
    for slot, mat in profiles.items():
        require(isinstance(mat, list) and len(mat) == REPEATS, f'{slot} needs three designs')
        for row in mat:
            require(isinstance(row, list) and len(row) == NCASES, f'{slot}: expected 64 test cases')
            require(all(v is None or (type(v) in (int, float) and math.isfinite(v)) for v in row),
                    f'{slot}: non-finite/non-numeric gap')
        eligible[slot] = [mean(col) for col in zip(*mat, strict=True)]
    vals, winners = [], []
    for i in range(NCASES):
        available = {k: v[i] for k, v in eligible.items() if v[i] is not None}
        value = min(available.values(), default=None)
        vals.append(value)
        winners.append([s for s, v in available.items() if math.isclose(v, value, abs_tol=TOL, rel_tol=0)])
    return vals, winners


def run_stats(group_scores):
    family = {f: mean(flatten(group_scores, v)) for f, v in PROBLEMS.items()}
    gids = {g: mean(group_scores[g]) for g in GROUPS}
    available = flatten(group_scores, GROUPS)
    complete = all(v is not None for v in available)
    valid_family = all(v is not None for v in family.values())
    return {
        'groups': gids, 'problems': family, 'three_problem_mean': mean(family.values()),
        'unweighted_case_mean': mean(available), 'case_sd': pstdev(available) if complete else None,
        'problem_range': max(family.values()) - min(family.values()) if valid_family else None,
        'set_cases_valid': sum(v is not None for v in available), 'set_cases_total': len(available),
    }


def score(dataset, *, partial=False):
    runs = dataset['runs']
    require(0 < len(runs) <= 3, 'Expected one to three complete paired runs')
    if not partial:
        require(len(runs) == 3, 'A complete report needs all three independently trained sets')
    ids = [str(r['id']) for r in runs]
    require(len(set(ids)) == len(runs), 'Duplicate outer-run identifier')
    profiles, stats, winners = {}, {}, {}
    for rid, run in zip(ids, runs, strict=True):
        profiles[rid], stats[rid], winners[rid] = {}, {}, {}
        for method in METHODS:
            blocks = run['methods'][method]
            require(set(blocks) == set(GROUPS), f'{method}: missing/unexpected test condition')
            slots = set(blocks[GROUPS[0]])
            groups, selected = {}, {}
            for g in GROUPS:
                require(set(blocks[g]) == slots, f'{rid}/{method}/{g}: frozen slots changed')
                groups[g], selected[g] = portfolio(blocks[g])
            profiles[rid][method] = groups
            stats[rid][method] = run_stats(groups)
            winners[rid][method] = selected
    overall = {m: {g: [mean(v) for v in zip(*(profiles[rid][m][g] for rid in ids), strict=True)]
                   for g in GROUPS} for m in METHODS}
    aggregate = {m: run_stats(overall[m]) for m in METHODS}
    groups = {}
    for g in GROUPS:
        labels = [classify(s, a) for s, a in zip(overall[METHODS[0]][g], overall[METHODS[1]][g], strict=True)]
        groups[g] = {s: labels.count(s) for s in sorted(set(labels))}
    return {
        'run_ids': ids, 'partial': partial, 'profiles': profiles, 'winners': winners,
        'per_run': stats, 'overall': overall, 'aggregate': aggregate, 'comparisons': groups,
        'usage': {str(r['id']): r.get('usage', {}) for r in runs}, 'metadata': dataset.get('metadata', {}),
    }


def export_records(scored, root):
    ids = scored['run_ids']
    with (root/'smoke-compare-case-scores.csv').open('w', newline='') as stream:
        out = csv.writer(stream)
        out.writerow(['global_case', 'condition', 'case_in_condition', 'Skill-S_gap_pct', 'AlgoEvo_gap_pct',
                      'AlgoEvo_minus_Skill-S_pp','comparison'] +
                     [f'{m}_run_{rid}_{field}' for rid in ids for m in METHODS for field in ('gap_pct','winning_slots')])
        for j,g in enumerate(GROUPS):
            for i in range(NCASES):
                s,a = (scored['overall'][m][g][i] for m in METHODS)
                by_run = []
                for rid in ids:
                    for m in METHODS:
                        by_run.extend([scored['profiles'][rid][m][g][i],
                                       '|'.join(scored['winners'][rid][m][g][i])])
                out.writerow([j*NCASES+i+1, g, i+1, s, a, subtract(a,s), classify(s,a), *by_run])
    summary = {k:v for k,v in scored.items() if k not in ('profiles','winners')}
    (root/'smoke-compare-metrics.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
