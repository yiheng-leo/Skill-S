"""Classify the evaluator errors without executing generated code. Counts keep all cases."""
from collections import Counter
from pathlib import Path
import sys,re
import core as c
import tables_abc as tab,readout
def category(t):
    if not t:return 'no_error'
    if t.startswith('No valid retained code'):return 'no_retained_program'
    if 'expected one finite score' in t:return 'score_list_size_or_nonfinite'
    if 'object is not iterable' in t:return 'not_iterable'
    if 'float() argument must' in t:return 'nonnumeric_element'
    if t.startswith('AssertionError'):return 'assertion'
    if 'Invalid current node' in t:return 'current_node_check'
    if 'invalid next node' in t:return 'invalid_next'
    if 'time' in t.lower() and ('timeout' in t.lower() or 'limit' in t.lower() or 'timed out' in t.lower()):return 'time'
    what=t.partition(':')[0]
    return what if re.match('^[a-zA-Z]+Error$',what) else 'other'
def run():
    rows=[];summary=[]
    for b,seeds in tab.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in tab.METHODS:
                q=Counter()
                for j,g in enumerate(refs[k]):
                    for rep,tag in enumerate(g):
                        rec=tab.load(s,tag)
                        board=bank[tag]
                        for i,f in enumerate(c.inner.F):
                            u,v=rec['trials'][f]
                            a,bad=[r['design'].count(-100) for r in (u,v)]
                            h1,h2=[category(r['error'])for r in (u,v)]
                            stored=bool(rec['sources'][f].strip())
                            assert stored==(min(a,bad)!=28)
                            m=board['scores'][40*i:40*(i+1)].count(-100)
                            errs=Counter(category(it['error'])for it in board['errors'] if it['case'].split('-')[1]==f)
                            assert sum(errs.values())==m
                            if not stored:assert m==40 and errs['no_retained_program']==m
                            q['n']+=1
                            q['h1_full_fail']+=a==28
                            q['h2_full_fail']+=bad==28
                            q['rescued']+=a==28 and bad<28
                            q['rescued_clean']+=a==28 and bad==0
                            q['no_program']+=not stored
                            q['same_category_no_program']+=(not stored)and h1==h2
                            q['fresh_failure_with_program']+=stored and m>0
                            q['cases_no_program']+=m*(not stored)
                            q['cases_with_program']+=m*stored
                            q['cases_total']+=m
                            rows.append(dict(seed=s,budget=b,method=k,slot=j+1,repeat=rep+1,problem=f,program=tag.split('/')[-1]+'_'+tag.split('/')[-2],
                               h1_design_fail=a,h2_design_fail=bad,h1_first_error=h1,h2_first_error=h2,
                               same_source=int(u['source']==v['source']),retained=int(stored),selection_fail=rec['selection'][i::3].count(-100),
                               confirmation_fail=m,confirmation_error_counts='|'.join(f'{e}={x}'for e,x in sorted(errs.items()))))
                assert q['n']==27 and q['rescued']+q['no_program']==q['h1_full_fail']
                summary.append(dict(seed=s,budget=b,method=k,**q))
    tab.save('failure_programs',rows);tab.save('failure_counts',summary)
    for b in c.BUDGETS:
        for k in ('set','opt'):
            packed=[r for r in summary if r['budget']==b and r['method']==k]
            if not packed:continue
            print(k,b,len(packed),'seeds',*[sum(r[field]for r in packed) for field in ['n','h1_full_fail','rescued','no_program','same_category_no_program','fresh_failure_with_program','cases_total']])
    if '--final'in sys.argv:
        assert len(rows)==4860 and len(summary)==180
        import csv
        with (tab.DATA/'scores.csv').open()as f:
            scores={(int(r['seed']),int(r['budget']),r['method']):r for r in csv.DictReader(f)}
        for r in summary:
            top=scores[r['seed'],r['budget'],r['method']]
            assert int(top['failures'])==r['cases_total']
            assert int(top['failed_programs'])==r['no_program']+r['fresh_failure_with_program']
if __name__=='__main__':run()

