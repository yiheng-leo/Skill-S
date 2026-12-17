import csv,json,math
from run import ROOT,replay_cost
from explicit_rules import compact,pairing,cost
maps=json.loads((ROOT/'instances.json').read_text()); D=json.loads((ROOT/'frozen/D-tours.json').read_text())
with (ROOT/'scores-explicit.csv').open('w') as f:
    w=csv.writer(f);w.writerow(['id','group','triplet','D','E','F'])
    for m,t in zip(maps,D,strict=True):
        p=m['coordinates'];d=[[math.dist(a,b) for b in p] for a in p];dem=m['demands'];q=m['capacity']
        scores=[replay_cost(m,t['actions'])]
        for rule in (compact,pairing):
            routes=rule(q,dem,d)
            assert sorted(sum(routes,[]))==list(range(1,len(p))) and all(sum(dem[v] for v in r)<=q for r in routes)
            scores.append(sum(cost(r,d) for r in routes))
        w.writerow([m['id'],m['distribution'],m['triplet'],*scores])
