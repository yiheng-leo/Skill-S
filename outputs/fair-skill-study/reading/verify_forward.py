"""Python 3 only. Rebuild group scores from long-form CSV. No model or solver required."""
import csv,collections,itertools,statistics as st,math,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def retrial(scores):
    deltas=[]
    for family in ('tsp','cvrp','bp'):
        grid=[item for (f,c),item in scores.items() if f==family]
        for leave in (1,2,3):
            seen=[[st.fmean(item[j,r] for r in (1,2,3) if r!=leave) for j in range(3)] for item in grid]
            whole=[st.fmean(z) for z in zip(*seen)]
            for vals,case in zip(seen,grid):
                def selected(v):
                    return st.fmean(case[j,leave] for j in range(3) if abs(v[j]-max(v))<=1e-9)
                deltas.append(selected(vals)-selected(whole))
    return st.fmean(deltas)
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
    return dict(redraw=retrial(scores),set=score,gain=score-max(single)/120,within_family_gain=score-per_family,worst_fifth=st.fmean(sorted(v)[:24]),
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
    assert count==25920 and len(by)==24
    rows={k:summarize(z) for k,z in by.items()}
    seeds=sorted(set(k[1] for k in rows))
    assert seeds==['501','502','503','601','602','603']
    cols=['set','gain','within_family_gain','redraw','tsp','cvrp','bp','worst_fifth']
    expected=json.loads((ROOT/'means.json').read_text())
    print('method',*cols,sep='\t')
    for m,ref in expected.items():
        values={k:st.fmean(rows[m,s][k] for s in seeds)for k in cols}
        assert all(abs(values[k]-ref[k])<1e-8 for k in cols)
        print(m,*[f"{values[k]:.3f}" for k in cols],sep='\t')
    for a,b in (('set','native'),('set','initial'),('set','individual')):
        for key in cols[:4]:
            pair=[rows[a,s][key]-rows[b,s][key] for s in seeds]
            q=st.fmean(pair);w=2.570581835636314*st.stdev(pair)/math.sqrt(6)
            print(a,b,key,f'mean {q:+.3f}, 95% t interval [{q-w:+.3f}, {q+w:+.3f}]')
    print('Verified all 25,920 scores, six training seeds per method.')
if __name__=='__main__':verify()
