"""Compare set selection rules on old development records, without reading test results."""
import itertools
import json
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / 'convergence-study'


def load(path):
    return json.loads(path.read_text())


def best_case(vectors):
    return fmean(max(row) for row in zip(*vectors, strict=True))


def select(keys, vectors, rule):
    def merit(team):
        rows = [vectors[k] for k in team]
        if rule == 'three individual means':
            return fmean(map(fmean, rows))
        if rule == 'coverage':
            return best_case(rows)
        return .75 * best_case(rows) + .25 * max(map(fmean, rows))
    return max(itertools.combinations(keys, 3), key=merit)


def main():
    entries = []
    for method, banks in load(OLD/'rerank/shortlists.json').items():
        for seed, bank in banks.items():
            keys = bank['short']
            reps = [{k: load(OLD/'records/followup-calibration'/str(rep)/seed/(k+'.json'))['selection']
                     for k in keys} for rep in (1, 2)]
            for direction in (0, 1):
                for fold in (0, 1):
                    # Adjacent blocks of four per family contain all two sizes × two distributions.
                    held = [i for i in range(36) if i//12 % 2 == fold]
                    fit = [i for i in range(36) if i not in held]
                    for rule in ('three individual means', 'coverage', 'coverage and anchor'):
                        vectors = {k:[reps[direction][k][i] for i in fit] for k in keys}
                        trio = select(keys, vectors, rule)
                        other = [[reps[1-direction][k][i] for i in held] for k in trio]
                        entries.append(dict(method=method, seed=seed, fold=fold, direction=direction,
                                            rule=rule, trained=best_case([vectors[k] for k in trio]),
                                            score=best_case(other), held=len(held), trio=trio))
    means = {}
    for row in entries:
        peers = [r for r in entries if (r['method'],r['rule']) == (row['method'],row['rule'])]
        means.setdefault(row['method'], {})[row['rule']] = (
            sum(r['score']*r['held'] for r in peers) / sum(r['held'] for r in peers))
    (ROOT/'replay-selection.json').write_text(json.dumps(dict(means=means, comparisons=entries), indent=2))
    print(json.dumps(means, indent=2))


if __name__ == '__main__':
    main()
