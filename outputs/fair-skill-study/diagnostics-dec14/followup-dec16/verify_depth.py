"""Check H2/H4 with the evaluator's operation order without changing any observation.

depth_results.py is covered by the signed experiment manifest and is kept intact.
Its independent check used statistics.fmean. The evaluator used statistics.mean.
Reconstruct the ranking with exact rational sums and one final rounding for design.
Use the existing fmean for the 40-case test summaries, where no draft is chosen.
"""
from statistics import mean,fmean
from fractions import Fraction
import hashlib,json
from unittest.mock import patch
import sys
import depth_study as d
import depth_results as frozen
from trial import CONF,HERE,read,env

def exact(values):
    return float(sum(map(Fraction,values),Fraction(0))/len(values))

def identity(val):
    raw=(json.dumps(val,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    return hashlib.sha256(raw).hexdigest()

def audit_mean(values):
    assert len(values) in (28,40)
    if len(values)==40:return fmean(values)
    answer=exact(values)
    assert answer==mean(values)
    return answer

def records():
    assert read(d.ROOT/'manifest.json')==d.inputs()
    seen=set()
    for s in CONF:
        todo=[]
        for dep in (2,4):
            hist=d.t.state(s,'transfer')if dep==2 else read(d.root(s)/'fit'/'state.json')
            for cand in hist['members']:
                for tag in cand['cache_tags']:
                    todo.append(('train',tag,dep,d.t.record(s,tag)if dep==2 else d.bundle(s,tag,dep)))
        for tag,limit in d.program_plan(s,d.exports(s))[2].items():
            for n in range(2,limit+1,2):
                todo.append(('test',tag,n,d.bundle(s,tag,n)))
        for role,tag,depth,path in todo:
            assert path not in seen
            seen.add(path)
            v=read(path)
            assert v['tag']==tag
            for k,p in enumerate(frozen.met.F):
                trials=v['trials'][p]
                scores=[t['design']for t in trials]
                assert len(scores)==depth and all(len(y)==28 for y in scores)
                def pick(fn):
                    return 1+min(range(depth),key=lambda i:(scores[i].count(-100),-fn(scores[i]),i))
                selected=v['selected'][p]
                assert selected==pick(exact)==pick(mean)==d.win(trials)['iteration']
                assert v['design'][k::3]==scores[selected-1]
                yield dict(seed=s,role=role,draw=int(tag.split('/')[3]),id=identity([s,tag,p,depth])[:24],problem=p,
                           depth=depth,selected=selected,check_fmean=pick(fmean),draft_scores=scores,
                           code_sha=identity(v['sources'][p]))
    assert len(seen)==666

def verify():
    q=list(records())
    mismatches=[v for v in q if v['selected']!=v['check_fmean']]
    print('Checked',len(q),'draft decisions. Original fmean check differs on',len(mismatches))
    for rec in mismatches:
        scores=rec['draft_scores']
        a,b=[scores[rec[k]-1]for k in ('selected','check_fmean')]
        print(rec['role'],rec['seed'],rec['problem'],rec['draw'],rec['selected'],rec['check_fmean'],
              'means',exact(a),exact(b),'largest case difference',max(abs(x-y) for x,y in zip(a,b)))
    assert len(q)==1998
    return q

if __name__=='__main__':
    assert sys.argv[1:]==['--final']
    verify()
    with patch.object(frozen,'fmean',audit_mean):
        frozen.report()
