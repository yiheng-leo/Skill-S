"""Post-hoc control for a repeated text differing only in its heading and punctuation.
Keep every original result, try all choices of one slot per normalized document.
"""
import hashlib,itertools,sys,re
from collections import defaultdict
from statistics import fmean
import pattern as p,scoring
from pattern import np,met
def canon(s):return re.sub(r'^#{1,6} (?=\S)','',s.strip()).removesuffix('.')
def fingerprint(s):return hashlib.sha256(s.encode()).hexdigest()
def metrics(x):
    # One score per actual slot, averaged over three writes.
    v=x.mean(1).reshape(len(x),3,40)
    a=v.max(0).mean();b=v.mean(-1).max(0).mean()
    return dict(set=float(a),fixed=float(b),gain=float(a-b))
def evaluate():
    out=[]
    for s,b,m,x,docs,_,holdout in p.generate('confirm'):
        norm=[fingerprint(canon(v))for v in docs]
        raw=list(map(fingerprint,docs))
        slots=defaultdict(list)
        for i,k in enumerate(norm):slots[k].append(i)
        choices=list(itertools.product(*slots.values()))
        values=[metrics(x[list(choice)])for choice in choices]
        old=metrics(x)
        new={k:fmean(r[k]for r in values)for k in old}
        assert all(v['set']<=old['set']+1e-8 for v in values)
        if m=='transfer'and s==91705:
            assert raw[1]!=raw[2] and norm[1]==norm[2]!=norm[0] and len(choices)==2
            assert docs[1][1:]+'.'==docs[2] and docs[1].startswith('## ')
        columns=dict(seed=s,method=m,unique_raw=len(set(raw)),unique_format=len(set(norm)),n_options=len(choices))
        for label,hashes in [('raw',raw),('norm',norm)]:
            columns.update({label+str(i+1):v for i,v in enumerate(hashes)})
        r=dict(**columns,**old,**{'reduced_'+k:v for k,v in new.items()})
        for k in old:
            r['min_'+k]=min(v[k]for v in values)
            r['max_'+k]=max(v[k]for v in values)
        out.append(r)
    return out
if __name__=='__main__':
    rows=evaluate()
    summary=list(scoring.subsets([{k:v for k,v in r.items()if k not in ('raw1','raw2','raw3','norm1','norm2','norm3')}for r in rows],('method',)))
    if '--final'in sys.argv:
        assert len(rows)==48
        assert [(r['method'],r['seed'])for r in rows if r['method']in ('transfer','informed') and r['unique_format']<3]==[('transfer',91705)]
        scoring.out('format_control',rows)
        scoring.out('format_summary',summary)
    for r in rows:
        if r['method']in ('transfer','informed')and r['unique_format']<r['unique_raw']:
            print(r['method'],r['seed'],r['unique_format'],'set and gain',*[round(r[k],3)for k in ('set','reduced_set','gain','reduced_gain')])
    for r in summary:
        if r['method']in ('transfer','informed','same','set'):print(r['method'],r['n'],*[round(r[k],3)for k in ('set','reduced_set','gain','reduced_gain')])
