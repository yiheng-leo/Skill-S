"""After inspecting the 72-opportunity chart, check three comparability concerns.

For each seed, compare Skill-S at its cap and SkillOpt at the last logged
checkpoint at or below the Skill-S cost. Also show the next one, absent
if there is none. Do not pick a checkpoint using its score. This conditions
on the trained proposal process. No fresh endpoints or training are scored.
"""
import csv,sys
import tables_abc as tb
import core,ledger,metrics_abc as met,replay_abc as replay
from sensitivity_abc import one
import numpy as np
from statistics import fmean

def metrics(s,record):
    blocks=[('selection',met.grouped([[tb.load(s,p)['selection']for p in g]for g in record['retained']]))]
    u=[[replay.lookup(s,t)for t in g]for g in record['retained']]
    if all(v is not None for g in u for v in g):
        blocks.append(('progress',np.asarray([[v['scores']for v in group]for group in u]).reshape(3,len(u[0]),3,40)))
    d={}
    for prefix,matrix in blocks:
        for label,data in [('native',met.best(matrix.mean(1))),('single',one(matrix))]:
            for k in ('set','fixed','gain'):
                d[prefix+'_'+label+'_'+k]=float(data[k].mean())
    return d

def run(final):
    data=list(csv.DictReader((tb.DATA/'paths.csv').open()))
    book=ledger.Book()
    rows=[]
    for b in core.BUDGETS:
        block=[]
        for s in core.SEEDS:
            a=[t for t in data if int(t['seed'])==s and t['method']=='set' and int(t['budget'])==b]
            z=[t for t in data if int(t['seed'])==s and t['method']=='opt' and int(t['horizon'])==b]
            if not a or not z:
                if final:raise ValueError(('missing',s,b))
                continue
            assert len(a)==1 and len(z)==b//6
            a=a[0]
            cache={}
            def received(method,r):
                key=method,int(r['budget'])
                if key not in cache:
                    snap=book.stream(s,method,b)[key[1]//6-1]
                    assert all(int(r[t])==snap[t] for t in ('budget','n_texts','train_tokens'))
                    numbers=metrics(s,snap)
                    for p in ('selection','progress'):
                        for m in ('set','fixed','gain'):
                            t=p+'_native_'+m
                            if r[p+'_'+m]:assert abs(float(r[p+'_'+m])-numbers[t])<1e-7
                            if final:assert t in numbers
                    cache[key]=numbers
                return cache[key]
            for axis in ('budget','n_texts','train_tokens'):
                threshold=int(a[axis])
                assert all(int(y[axis])>=int(x[axis])for x,y in zip(z,z[1:]))
                low=[v for v in z if int(v[axis])<=threshold]
                high=[v for v in z if int(v[axis])>=threshold]
                for side,rr in [('floor',low[-1]if low else None),('ceiling',high[0]if high else None)]:
                    if not rr:continue
                    detail=dict(seed=s,horizon=b,match=axis,side=side)
                    for label,x in [('set',a),('opt',rr)]:
                        for key in ('budget','n_texts','train_tokens','draws'):detail[label+'_'+key]=int(x[key])
                        d=received(label,x)
                        for p in ('selection','progress'):
                            for t in ('native','single'):
                                for m in ('set','fixed','gain'):
                                    v=p+'_'+t+'_'+m
                                    detail[label+'_'+v]=d.get(v,'')
                    block.append(detail)
        if len({q['seed']for q in block})<len(core.SEEDS):
            if final:raise ValueError('incomplete exposure check')
            continue
        rows+=block
        for axis in ('budget','n_texts','train_tokens'):
            for side in (['floor']if axis=='budget' else ['floor','ceiling']):
                g=[q for q in block if q['match']==axis and q['side']==side]
                def num(key):
                    if not g or any(q[key]=='' for q in g):return '--'
                    return round(fmean(q[key]for q in g),3)
                print(b,axis,side,len(g),*(num(k+'_'+t)for k in ('set','opt')for t in
                 ('budget','n_texts','selection_single_set','progress_native_set','progress_single_set','progress_single_gain')))
    tb.save('exposure',rows)
if __name__=='__main__':run('--final'in sys.argv)

