"""Offline routing audit of new ordinary CS/LS proposals on design instances only.

Parse historical program syntax, never execute generated source. An independent
greedy continuation probe below is ordinary trusted code, not another LLM run.
"""
import ast
import importlib.util
import json
from collections import Counter
from pathlib import Path
from statistics import fmean, median


ROOT = Path(__file__).resolve().parents[1]
EVALUATOR = Path(__file__).resolve().parents[3] / 'src/skill_s/evaluation.py'
SEEDS = (101, 102, 103, 201, 202, 203)


def read(path):
    return json.loads(path.read_text())


def classify(source):
    """Recognize a repeated deletion loop or an indexed non-depot edge."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return 'syntax error'
    internal_edge = False
    for node in ast.walk(tree):
        if isinstance(node, ast.While) or (
            isinstance(node, ast.For) and isinstance(node.iter, ast.Call)
            and isinstance(node.iter.func, ast.Name) and node.iter.func.id == 'range'
        ):
            if any(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                   and call.func.attr in ('pop', 'remove') for call in ast.walk(node)):
                return 'deletion loop'
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Subscript):
            inner = node.value
            if (isinstance(inner.value, ast.Name) and inner.value.id == 'distances'
                    and isinstance(inner.slice, ast.Name) and isinstance(node.slice, ast.Name)
                    and inner.slice.id != node.slice.id
                    and not {'current', 'depot'} & {inner.slice.id, node.slice.id}):
                internal_edge = True
    return 'internal edge' if internal_edge else 'other'


def candidates(family):
    for seed in SEEDS:
        state = read(ROOT / 'skills' / f'seed-{seed}' / 'state.json')
        for member in state['members']:
            if member['operator'] == 'initial':
                continue
            tag = member['eval_tag']
            assert tag == f"fair-skills/{seed}/{member['id']}"
            doc = read(ROOT / 'records' / f'{tag}.json')
            assert doc['skill'] == member['skill'] and doc['tag'] == tag
            for trial in doc['trials'][family]:
                scores = trial['design']
                assert len(scores) == 28
                yield dict(seed=seed, skill=member['id'], draft=trial['iteration'],
                           marker=classify(trial['source']), valid=-100 not in scores,
                           score=fmean(scores))


def probe(horizon, *, duplicate_first=False, invert_return=False):
    """At a branching decision, compare equal numbers of simulated visits."""
    def choose(current, depot, unvisited, *args):
        distances = args[-1]
        capacitated = len(args) == 3
        if capacitated:
            capacity, demands, _ = args
            if current != depot or len(unvisited) < 3:
                return min(unvisited, key=lambda j: (distances[current][j], j))
        best, score = None, float('inf')
        for start in unvisited:
            remaining = list(unvisited)
            remaining.remove(start)
            at = start
            cost = distances[current][at] * (2 if duplicate_first else 1)
            if capacitated:
                left = capacity - demands[at]
            visited = 1
            while remaining and (horizon is None or visited < horizon):
                options = remaining
                if capacitated:
                    options = [j for j in remaining if demands[j] <= left]
                    if not options:
                        cost += distances[at][depot]
                        at, left = depot, capacity
                        options = remaining
                nxt = min(options, key=lambda j: distances[at][j])
                cost += distances[at][nxt]
                at = nxt
                remaining.remove(at)
                if capacitated:
                    left -= demands[at]
                visited += 1
            if (not remaining) != invert_return:
                cost += distances[at][depot]
            if cost < score - 1e-6 or (abs(cost - score) < 1e-6 and start < best):
                best, score = start, cost
        return best
    return choose


def main():
    spec = importlib.util.spec_from_file_location('trusted', EVALUATOR)
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    design = read(ROOT / 'instances.json')['design']
    for family in ('tsp', 'cvrp'):
        proposals = list(candidates(family))
        assert len(proposals) == 364
        assert len({(p['seed'], p['skill']) for p in proposals}) == 182
        print(family, 'marker, drafts, valid drafts, raw mean, valid mean, valid median, valid max')
        for label in ('deletion loop', 'internal edge', 'other', 'syntax error'):
            group = [p for p in proposals if p['marker'] == label]
            if not group:
                continue
            valid = [p['score'] for p in group if p['valid']]
            print(label, len(group), len(valid), round(fmean(p['score'] for p in group), 3),
                  *([round(x, 3) for x in (fmean(valid), median(valid), max(valid))] if valid else []))
        print('Loop drafts by seed and validity',
              Counter((p['seed'], p['valid']) for p in proposals if p['marker'] == 'deletion loop'))
        print('Valid-design leader', max((p for p in proposals if p['valid']), key=lambda p:p['score']))
        cases = [c for c in design if c['family'] == family]
        def measure(policy):
            return [100 * (evaluator.reference_cost(c) / evaluator.objective(c, policy) - 1) for c in cases]
        if family == 'tsp':
            example, policy = 's35', probe(None, duplicate_first=True)
        else:
            example, policy = 's24', probe(11, invert_return=True)
        prior = read(ROOT / f'records/fair-skills/102/{example}.json')['trials'][family][0]['design']
        assert max(abs(x-y) for x,y in zip(measure(policy), prior, strict=True)) < 1e-8
        print('Reconstructed design example verified', example, len(prior))
        short = measure(probe(2))
        for n in (1, 2, 5, 11, None):
            scores = measure(probe(n))
            wins = sum(x > y + 1e-8 for x, y in zip(scores, short, strict=True))
            losses = sum(x < y - 1e-8 for x, y in zip(scores, short, strict=True))
            print('Visit budget', n, 'mean', round(fmean(scores), 3), 'wins, losses vs 2', wins, losses)


if __name__ == '__main__':
    main()
