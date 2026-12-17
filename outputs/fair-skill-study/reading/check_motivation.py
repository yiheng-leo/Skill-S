"""Verify Figure 1 from archived CSV files. No generated code or model calls."""
from pathlib import Path
from collections import defaultdict, Counter
import csv, math, json
here=Path(__file__).resolve().parent
src=here.parents[1]/'cross-routing'/'shared-demand'
panel=defaultdict(list)
order=['Farthest insertion','Farthest seed','Nearest next','Highest saving · partner swaps']
for path in sorted(src.glob('confirmation-*.csv')):
    with path.open() as f:
        for row in csv.DictReader(f):
            costs=tuple(float(row[k]) for k in order)
            assert min(costs)>0
            panel[row['problem']+' / '+row['type']].append((int(row['seed']),costs))
assert len(panel)==9
data={}
for label,cases in panel.items():
    assert len({i for i,_ in cases})==len(cases)==48
    win=Counter()
    for _,c in cases:
        w=[i for i,a in enumerate(c) if math.isclose(a,min(c),abs_tol=1e-9,rel_tol=0)]
        win[order[w[0]] if len(w)==1 else 'tie']+=1
    sums=[sum(costs) for costs in zip(*(c for _,c in cases))]
    oracle=sum(min(c) for _,c in cases)
    data[label]=dict(wins=dict(win),best_fixed=order[sums.index(min(sums))],fixed_total=min(sums),oracle_total=oracle,
                     total_reduction_percent=100*(1-oracle/min(sums)))
example=data['Open CVRP / Uniform']
assert [example['wins'].get(k,0) for k in order]==[0,1,23,24]
assert sum(data[l]['wins'][order[0]] for l in data if l.startswith('TSP'))==144
assert data['CVRP / Heavy demand']['wins'][order[-1]]==37
assert data['Open CVRP / Heavy demand']['wins'][order[-1]]==48
assert round(example['total_reduction_percent'],2)==4.11
(here/'motivation-check.json').write_text(json.dumps(data,indent=2))
print(example)
