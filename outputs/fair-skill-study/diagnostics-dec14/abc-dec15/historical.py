"""Rebuild the older starting-point comparisons from raw held-out scores.
These are contextual checks only. No pooling with experiment A, B, or C.
"""
import csv,statistics as st
from pathlib import Path
import tables_abc as tb
from core import OLD,env,read,x
import metrics_abc as m
import numpy as np
ORIG=OLD.parent/'lace-rounds-v1'
def evaluate(n,group,seeds,codes,saved):
    assert [t['family']for t in data[group]]==[f for f in m.F for _ in range(40)]
    a=np.array(codes,dtype=float).reshape(3,3,3,40)
    out=m.snapshot(a)
    for key,label in zip(('set','fixed','gain'),('U','fixed','within')if group=='three'else ('set','fixed','gain')):
        assert abs(out[key]-float(saved[label]))<1e-7
    return dict(panel=group,seed=seeds,method=n,**out,failed_programs=int((a==-100).any(-1).sum()))

data={}
def main():
    final=[]
    a=read(ORIG/'frozen.json')
    q=read(ORIG/'scores.json')
    data['three']=read(ORIG/'instances.json')['cases']
    assert [v['id']for v in data['three']]==q['ids']
    table={(r['seed'],r['arm']):r for r in csv.DictReader((ORIG/'sets.csv').open(encoding='utf-8-sig'))}
    starters=a['teams']['701']['texts']['initial']
    assert len(set(starters))==3
    for seed,listing in a['teams'].items():
        assert listing['texts']['initial']==starters
        for k,old in [('initial','initial'),('set','joint'),('opt','native')]:
            raw=[[q['rows'][key]['scores'] for key in group]for group in listing['tags'][old]]
            final.append(evaluate(k,'three',int(seed),raw,table[seed,old]))
    man=read(OLD/'outer'/'manifest.json')
    assert starters[0]==man['starting']['A-strict']
    assert man['training']==env.digest(env.CASES)
    planned={(t['seed'],t['group']):t for t in csv.DictReader((OLD/'outer_scores.csv').open())}
    for init in ('A-strict','simple','minimal'):
        for s in man['seeds']:
            data[init]=x.panel(s)
            assert env.digest(data[init])==man['panels'][str(s)]
            for k in ['initial','set','opt']:
                label=init+('-unchanged'if k=='initial'else '-36-3-'+k)
                name=f'{s}-{label}.json'
                rec=read(OLD/'outer'/'scores'/name)
                sk=read(OLD/'outer'/'frozen'/name)
                assert env.digest(sk)==rec['hash']
                if k=='initial':assert sk==[man['starting'][init]]*3
                for ix,t in enumerate(rec['rows']):
                    assert t['tag']==f'impl/readout/{s}/{ix:03d}/'+env.digest(sk[ix//3])[:24]
                final.append(evaluate(k,init,s,[r['scores']for r in rec['rows']],planned[str(s),label]))
    check=[]
    for group in data:
        for k in ['initial','set','opt']:
            rows=sorted([r for r in final if r['panel']==group and r['method']==k],key=lambda t:t['seed'])
            assert len(rows)==(6 if group=='three'else 3)
            info=dict(starter=group,method=k,n=len(rows),seeds='|'.join(str(t['seed']) for t in rows))
            info.update({key:st.fmean(r[key]for r in rows)for key in ('set','fixed','gain','tsp_set','cvrp_set','bp_set')})
            info.update(failed=sum(r['failed_programs']for r in rows),total=27*len(rows))
            check.append(info)
            print(group,k,*(round(info[t],3)for t in ('set','fixed','gain')),info['failed'],'/',info['total'])
    tb.save('earlier_starts',check)
if __name__=='__main__':main()

