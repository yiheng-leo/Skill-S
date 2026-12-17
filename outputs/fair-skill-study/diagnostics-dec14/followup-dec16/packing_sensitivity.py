"""Offline sensitivity for long streams with a different failure score.

Added after seeing partial execution failures. Original scores remain unchanged.
"""
import csv,gzip
from collections import defaultdict
from statistics import fmean
from pathlib import Path
from itertools import product
import scoring
from trial import CONF,HERE
from trial import plan

def recompute(entries,seeds=CONF):
    scores=defaultdict(dict)
    for row in entries:
        tag=int(row['seed']),row['method'],int(row['n'])
        pt=int(row['slot']),int(row['draw']),row['stream']
        assert pt not in scores[tag]
        count=int(row['used'])
        ref=int(row['reference'])
        value=None if count==-1 else 100*(ref/count-1)
        assert abs(float(row['score'])-(-100 if value is None else value))<1e-8
        scores[tag][pt]=value
    names=plan(seeds[0])
    assert set(scores)==set(product(seeds,names,(64,200,1000)))
    out=[]
    for key,entry in sorted(scores.items()):
        seed,m,n=key
        streams=sorted({p[-1]for p in entry})
        assert len(streams)==60 and len(entry)==540
        row={'seed':seed,'method':m,'n':n,'missing':sum(q is None for q in entry.values()),
            'affected':len({(i,j) for (i,j,k),v in entry.items() if v is None}),
            'complete':sum(all(entry[i,j,k] is not None for i in (1,2,3)for j in (1,2,3))for k in streams)}
        for penalty in (100,25):
            def value(i,j,k):
                v=entry[i,j,k]
                return -penalty if v is None else v
            groups=[[fmean(value(i,j,k) for j in (1,2,3))for k in streams]for i in (1,2,3)]
            covering=fmean(max(p)for p in zip(*groups))
            fixed=max(map(fmean,groups))
            row.update({f'set_{penalty}':covering,f'fixed_{penalty}':fixed,f'gain_{penalty}':covering-fixed})
        out.append(row)
    return out

if __name__=='__main__':
    with gzip.open(HERE/'tables/packing_transfer_programs.csv.gz','rt')as f:
        results=recompute(csv.DictReader(f))
    with (HERE/'tables/packing_transfer_seeds.csv').open()as f:
        original={(int(r['seed']),r['method'],int(r['n'])):r for r in csv.DictReader(f)}
    for r in results:
        a=original[r['seed'],r['method'],r['n']]
        for k in ('set','fixed','gain'):
            assert abs(r[k+'_100']-float(a[k]))<1e-7
        assert abs(r['missing']/540-float(a['failure']))<1e-7
    scoring.out('packing_sensitivity',results)
    for m in plan(CONF[0]):
        series=[r for r in results if r['method']==m and r['n']==1000]
        print(m,'1,000 items. Missing, affected, complete and Set at -100 and -25',
             *[sum(v[k]for v in series)for k in ('missing','affected','complete')],
             *[round(fmean(v[k]for v in series),4)for k in ('set_100','set_25')])
