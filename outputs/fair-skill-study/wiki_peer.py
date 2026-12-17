"""Give the training wiki explicit evidence of gains over the preceding set."""
import argparse
from statistics import fmean

import wiki_train
from skills_train import ROOT


PROTOCOL = 'wiki-peer-v1'
ARM = 'fair-wiki-peer'
OUT = ROOT / 'wiki-peer'
EPS = 1e-8
INVALID = -100.0


def compare_group(observations):
    """Compare valid candidates against the earlier set before any replacement."""
    valid = [row for row in observations
             if min(row['previous_best'], row['first'], row['second']) > INVALID]
    result = {'valid_cases': len(valid), 'excluded_cases': len(observations) - len(valid)}
    if not valid:
        return result
    deltas = [r['selected'] - r['previous_best'] for r in valid]
    joint = [min(r['first'], r['second']) - r['previous_best'] for r in valid]
    result.update(
        selected_mean_difference=round(fmean(deltas), 3),
        selected_wins=sum(d > EPS for d in deltas),
        selected_mean_positive_gain=round(fmean(max(0, d) for d in deltas), 3),
        both_drafts_win=sum(d > EPS for d in joint),
        weaker_draft_mean_positive_gain=round(fmean(max(0, d) for d in joint), 3),
    )
    # The same design case must support both drafts to take precedence.
    i = max(range(len(joint)), key=lambda j: (joint[j], deltas[j]))
    if joint[i] <= EPS:
        i = max(range(len(deltas)), key=deltas.__getitem__)
    if deltas[i] > EPS:
        result['winning_example'] = {
            k: round(v, 3) if isinstance(v, float) else v for k, v in valid[i].items()
        }
    return result


def annotate(packets, candidate, previous, cases):
    """Only preceding parents and design rows enter this additional evidence."""
    if len(previous) != 3:
        raise ValueError('The previous set must have three members.')
    for packet in packets:
        case_indices = [i for i, case in enumerate(cases) if case['family'] == packet['family']]
        grouped = {g['group']: [] for g in packet['groups']}
        for i, row in zip(case_indices, packet['raw_case_scores'], strict=True):
            if cases[i]['id'] != row['id'] or cases[i]['group'] != row['group']:
                raise ValueError('Peer evidence no longer aligns with design cases.')
            previous_best = max(p['design'][i] for p in previous)
            selected = candidate['design'][i]
            if selected not in (row['first'], row['second']):
                raise ValueError('Selected program differs from both evaluated drafts.')
            grouped[row['group']].append(dict(id=row['id'], previous_best=previous_best,
                                             first=row['first'], second=row['second'],
                                             selected=selected))
        packet['versus_previous_set'] = {
            'baseline': 'Best retained program per design case from the preceding set, before replacing anyone. '
                        'Selected means the draft retained by the inner search. '
                        'Positive gains average over valid cases including zero for nonwins. '
                        'The weaker draft is the lower score on that case.',
            'by_group': {name: compare_group(rows) for name, rows in grouped.items()},
        }


def train(seed, env):
    return wiki_train.train(seed, env, OUT / f'seed-{seed}', arm=ARM,
                            protocol=PROTOCOL, annotate=annotate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seed', type=int)
    args = parser.parse_args()
    import fair_shared
    train(args.seed, fair_shared)
