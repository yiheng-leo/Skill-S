"""Prepare 40 matched triplets of CVRP instances for a one-shot skill diagnostic."""
from pathlib import Path
import json
import random
ROOT = Path(__file__).resolve().parent

def point(rng):
    return [rng.random(), rng.random()]

def triplet(i):
    seed = 2026130900 + i
    rng = random.Random(seed)
    n = 50
    capacity = 40
    depot = point(rng)
    uniform = [point(rng) for _ in range(n)]
    demands = [rng.randint(1, 9) for _ in range(n)]
    heavy = [rng.randint(16, 28) for _ in range(n)]
    centers = [[rng.uniform(.2, .8), rng.uniform(.2, .8)] for _ in range(rng.randint(3, 6))]
    clustered = []
    for _ in range(n):
        center = rng.choice(centers)
        while True:
            xy = [rng.gauss(v, .06) for v in center]
            if all(0 <= v <= 1 for v in xy):
                clustered.append(xy)
                break
    for kind, coords, orders in [('uniform', uniform, demands), ('clustered', clustered, demands),
                                 ('heavy', uniform, heavy)]:
        yield dict(id=f'{kind}-{i:02}', triplet=i, seed=seed, family='cvrp', distribution=kind,
                   depot=0, coordinates=[depot, *coords], demands=[0, *orders], capacity=capacity)

if __name__ == '__main__':
    maps = [m for i in range(40) for m in triplet(i)]
    assert len({m['id'] for m in maps}) == 120
    for a,b,c in zip(maps[::3],maps[1::3],maps[2::3]):
        assert a['coordinates'] == c['coordinates'] and a['demands'] == b['demands']
        assert all(len(m['coordinates']) == len(m['demands']) == 51 for m in (a,b,c))
    (ROOT/'instances.json').write_text(json.dumps(maps,separators=(',',':'))+'\n')
