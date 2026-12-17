"""Vary a descriptive winner threshold on shared valid cases. No model calls."""
import itertools,csv
from collections import Counter
from operator import itemgetter
from pattern import np,met,scoring,generate
from trial import CONF,HERE

LEVELS=(0,.25,.5,1,2,3,5,10)
def collect():
    source=list(csv.DictReader((HERE/'tables/switch_seeds.csv').open()))
    methods=('informed','transfer');out=[]
    for s,it in itertools.groupby(generate('confirm'),itemgetter(0)):
        records={m:(x,panel) for _,b,m,x,docs,_,panel in it if m in methods}
        panel=records['transfer'][1];assert panel==records['informed'][1]
        good=np.logical_and.reduce([(v[0]>-100).all(axis=(0,1))for v in records.values()])
        blocks={}
        for i,item in enumerate(panel):
            blocks.setdefault((item['family'],item['size'],item['group']),[]).append(i)
        assert len(blocks)==12 and all(len(group)==10 for group in blocks.values())
        common=sum(good[ids].sum()>=2 for ids in blocks.values())
        for m in methods:
            x=records[m][0]
            margin=np.stack([x[a].min(axis=0)-np.delete(x,a,0).max(axis=(0,1))for a in range(3)])
            entry,=[r for r in source if r['method']==m and r['part']==str(s)]
            assert common==int(entry['shared_enough'])
            prev=12
            for cutoff in LEVELS:
                wins=(margin>cutoff+met.EPS)&good[None,:]
                assert (wins.sum(0)<=1).all()
                counts=Counter({f:0 for f in met.F})
                for (f,_,_),ids in blocks.items():
                    counts[f]+=int(wins[:,ids].any(1).sum()>=2)
                n=sum(counts.values())
                if not cutoff:assert int(entry['shared_changed'])==n
                assert 0<=n<=min(common,prev)
                out.append(dict(method=m,seed=s,margin=cutoff,comparable=int(common),cases=int(good.sum()),decisive=int(wins.sum()),groups=n,**counts))
                prev=n
    assert len(out)==6*2*len(LEVELS)
    return out
if __name__=='__main__':
    out=collect()
    scoring.out('switch_margins',out)
    for t in LEVELS:
        print(t,*[list(r['groups']for r in out if r['margin']==t and r['method']==m) for m in ('transfer','informed')])

