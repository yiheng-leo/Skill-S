"""Compare absolute repeat scores with the corresponding one-slot-per-family policy."""
from replication_gap import read,ROOT,analyze,transform,FAMILIES
from statistics import fmean
import json,sys
from collections import defaultdict
def make(name):
    arms=defaultdict(dict)
    for folder in sorted((ROOT/name).glob('cohort-*')):
        raw=read(folder/'scores.json')['results']
        panel=read(folder/'instances.json')
        assert [a['family'] for a in panel]==[k for k in FAMILIES for _ in range(40)]
        for method,by in raw.items():
            for s,rows in by.items():
                x=transform(rows)
                r={f:analyze(x[:,:,j*40:j*40+40]) for j,f in enumerate(FAMILIES)}
                arms[method][s]=dict(by=r,means={k:fmean(z[k] for z in r.values()) for k in ['oracle','family','oracle_gain','selected_new','family_new','gain_new']})
    means={}
    for m,data in arms.items():
        assert len(data)==6
        means[m]={k:fmean(v['means'][k] for v in data.values()) for k in data['701' if name=='confirm-study' else '501']['means']}
        print(m,*[f'{k} {x:.4f}' for k,x in means[m].items()])
    (ROOT/name/'absolute.json').write_text(json.dumps(dict(means=means,by_seed=arms),indent=1))
if __name__=='__main__':make(sys.argv[1])

