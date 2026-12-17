"""A deliberately strict repeatability check. No new skill or program outputs.
Report paired and all-pairings wins separately, including identical text controls.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
from pathlib import Path
from itertools import combinations
from collections import Counter,defaultdict
import sys,statistics,csv
import numpy as np
import scoring
from trial import c,env,metrics_abc as met,DEV,CONF,read,home,HERE,panel,record
import readout
import repeatability

def diagnostic(x):
    # x = slot, implementation, case.
    assert x.shape==(3,3,40)
    clean=(x>-100).all((0,1))
    eps=met.EPS
    paired=np.zeros((3,40),dtype=bool)
    strict=np.zeros_like(paired)
    lower=x.min(1)
    upper=x.max(1)
    gaps=[]
    for j in range(3):
        other=np.delete(x,j,0)
        gaps.append(lower[j]-other.max((0,1)))
        paired[j]=clean & ((x[j]-other.max(0))>eps).all(0)
        strict[j]=clean & (gaps[j]>eps)
    gaps=np.array(gaps)
    assert (strict<=paired).all() and (paired.sum(0)<=1).all()
    def both(arr):
        a=arr.sum(1)
        size=sorted(a)[-2]
        return int(size>0),int(size)
    plain=x.mean(1)
    avg=np.array([clean & (plain[j]>np.delete(plain,j,0).max(0)+eps) for j in range(3)])
    result=dict(n=40,eligible=int(clean.sum()))
    for k,w in [('averaged',avg),('paired',paired),('strong',strict)]:
        anypair,ns=both(w)
        result.update({k+'_unique':int(w.sum()),k+'_directions':int(w.any(1).sum()),k+'_both':anypair,k+'_second':ns})
    # Center by map and by skill within each implementation. Preserve whole maps.
    enough=clean.sum()>=2
    result['has_two_cases']=int(enough)
    if enough:
        y=x[:,:,clean]
        y=y-y.mean(0,keepdims=True)
        y=y-y.mean(2,keepdims=True)
        square=float(np.mean(y*y))
        cross=statistics.fmean(float((y[:,i]*y[:,j]).mean())for i,j in combinations(range(3),2))
        assert -square/2-1e-8<=cross<=square+1e-8
        result.update(variation=square,covariance=cross)
    else:result.update(variation='',covariance='')
    return result,gaps,strict

def generate(stage):
    if stage=='dev' or stage=='confirm':
        ids=DEV if stage=='dev'else CONF
        for s in ids:
            folder=home(s)
            if not (folder/'end.json').exists():continue
            use=read(folder/'frozen.json')['docs']
            refs=read(folder/'end.json')['refs']
            for m,grid in refs.items():
                xs=np.array([[read(folder/'scored'/(k.replace('/','_')+'.json'))['scores']for k in g]for g in grid])
                paths=[[record(s,k)for k in g]for g in grid]
                yield s,36,m,xs,use[m],paths,panel(s)
    else:
        assert stage=='abc'
        for s in c.SEEDS:
            for b in (36,72,144):
                if not (c.base(s)/'test'/f'b{b}.json').exists():continue
                q,refs,d=readout.retrieve(s,b)
                for m,grid in refs.items():
                    xs=np.array([[d[k]['scores']for k in g] for g in grid])
                    paths=[[c.cached(s,k) for k in g]for g in grid]
                    yield s,b,m,xs,q['docs'][m],paths,c.panel()

def table(stage):
    rows=[];example=[];grouped=defaultdict(list)
    for s,b,method,xs,docs,paths,cases in generate(stage):
        for j,f in enumerate(met.F):
            sl=slice(40*j,40*j+40)
            x=xs[:,:,sl]
            res,gaps,strict=diagnostic(x)
            rep,ex=repeatability.decompose(x)
            leader=x.mean((1,2))
            best=np.flatnonzero(leader>=max(leader)-met.EPS)
            common=dict(seed=s,budget=b,method=method,family=f)
            distinct=len(set(docs))
            common['texts']=distinct
            r=dict(**common,**res,retakes=len(ex),held=rep['held_gain'],valid_component=rep['held_gain_valid'],
                   failure_component=rep['failure_delta'],improved=rep['improved'],worse=rep['worse'],same=rep['level'])
            rows.append(r)
            grouped[b,method].append(r)
            if res['strong_both']:
                for slot,i in zip(*np.nonzero(strict)):
                    item=cases[40*j+i]
                    assert item['family']==f
                    rec=dict(**common,instance=item['id'],group=item['group'],index=i+1,winner=slot+1,gap=gaps[slot,i],family_best='|'.join(str(h+1) for h in best),
                             **{f's{h+1}_r{k+1}':x[h,k,i] for h in range(3)for k in range(3)})
                    example.append(rec)
    summary=[]
    for (b,m),items in grouped.items():
        subset=[v for v in items if v['has_two_cases']]
        row=dict(budget=b,method=m,seeds=len(items)//3,blocks=len(items))
        for k in items[0]:
            if k in ('budget','method','seed','family','texts'):continue
            if k in ('variation','covariance'):val=statistics.fmean(r[k]for r in subset) if subset else ''
            elif k in ('held','valid_component','failure_component'):val=statistics.fmean(r[k]for r in items)
            else:val=sum(r[k]for r in items)
            row[k]=val
        row['strong_seeds']=len({v['seed']for v in items if v['strong_both']})
        row['strong_distinct_blocks']=sum(v['texts']==3 and v['strong_both']for v in items)
        row['paired_distinct_blocks']=sum(v['texts']==3 and v['paired_both']for v in items)
        summary.append(row)
    for suffix,records in [('blocks',rows),('overview',summary),('examples',example)]:scoring.out('pattern_'+stage+'_'+suffix,records)
    for z in summary:
        if stage=='abc' and z['method']not in ('set','opt','same','start'):continue
        print(z['budget'],z['method'],'blocks',z['blocks'],'avg / paired / strong / strong+distinct',*[z[k]for k in ('averaged_both','paired_both','strong_both','strong_distinct_blocks')],'held, valid part',round(z['held'],3),round(z['valid_component'],3))
    return summary

def verify():
    z=np.zeros((3,3,40));r,_,_=diagnostic(z)
    assert r['strong_both']==r['strong_unique']==r['variation']==r['covariance']==0
    z[0,:,0:24]=5;z[1,:,24:]=6
    r,_,x=diagnostic(z)
    assert r['strong_both']and r['strong_second']==16 and np.isclose(r['covariance'],r['variation'])
    z[2,1,24:]=-100
    r,_,x=diagnostic(z);assert not r['strong_both']and r['eligible']==24
    z[2,1,24:]=0
    z[0,:,0:24]=np.array([1,3,5])[:,None]
    z[2,:,0:24]=np.array([0,2,4])[:,None]
    r,_,_=diagnostic(z);assert r['paired_both']and not r['strong_both']
if __name__=='__main__':
    verify()
    if len(sys.argv)>1:table(sys.argv[1])

