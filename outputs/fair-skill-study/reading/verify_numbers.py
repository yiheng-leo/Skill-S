"""Python 3 only. Rebuild group scores from long-form CSV. No model or solver required."""
import csv,collections,itertools,statistics as st,math,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def summarize(scores):
    assert len(scores)==120
    v=[]
    fam=collections.defaultdict(list)
    single=[0.]*3
    for (f,case),grid in sorted(scores.items()):
        assert len(grid)==9
        mean=[st.fmean(grid[i,r] for r in (1,2,3)) for i in range(3)]
        single=[a+b for a,b in zip(single,mean)]
        fam[f].append(mean)
        v.append(max(mean))
    assert len(fam)==3 and all(len(t)==40 for t in fam.values())
    per_family=st.fmean(max(st.fmean(x) for x in zip(*items)) for items in fam.values())
    score=st.fmean(v)
    return dict(set=score,gain=score-max(single)/120,within_family_gain=score-per_family,worst_fifth=st.fmean(sorted(v)[:24]),
        **{k:st.fmean(max(r) for r in s)for k,s in fam.items()})
def verify():
    by=collections.defaultdict(lambda:collections.defaultdict(dict))
    matched={};count=0
    with (ROOT/'case_scores.csv').open(encoding='utf-8',newline='') as fp:
        for r in csv.DictReader(fp):
            m,s,f,case,slot,rep,v=r['method'],r['seed'],r['family'],r['case'],int(r['slot']),int(r['draw']),float(r['score'])
            ident=(s,f,case,slot,rep,r['document_hash'])
            assert v==matched.setdefault(ident,v) and math.isfinite(v)
            target=by[m,s][f,case]
            assert (slot,rep) not in target
            target[slot,rep]=v;count+=1
    assert count==32400 and len(by)==30
    rows={k:summarize(z) for k,z in by.items()}
    seeds=sorted(set(k[1] for k in rows))
    assert seeds==['301','302','303','401','402','403']
    cols=['set','gain','within_family_gain','tsp','cvrp','bp','worst_fifth']
    expected=json.loads((ROOT/'means.json').read_text())
    print('method',*cols,sep='\t')
    for m,ref in expected.items():
        values={k:st.fmean(rows[m,s][k] for s in seeds)for k in cols}
        assert all(abs(values[k]-ref[k])<1e-8 for k in cols)
        print(m,*[f"{values[k]:.3f}" for k in cols],sep='\t')
    for a,b in (('skills','native'),('skills','initial'),('skills','individual'),('free','native')):
        for key in cols[:3]:
            pair=[rows[a,s][key]-rows[b,s][key] for s in seeds]
            q=st.fmean(pair);w=2.570581835636314*st.stdev(pair)/math.sqrt(6)
            print(a,b,key,f'mean {q:+.3f}, 95% t interval [{q-w:+.3f}, {q+w:+.3f}]')
    print('Verified all 32,400 scores, six training seeds per method.')
if __name__=='__main__':verify()
