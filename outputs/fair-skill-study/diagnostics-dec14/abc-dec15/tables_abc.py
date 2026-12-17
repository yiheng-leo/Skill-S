"""Offline publication tables for the A/B/C study. No chat, no generated program execution.
Run with the same Python as batch.py. For interim reports only complete blocks can enter a paired table.
"""
import os,sys,json,csv,shutil,time
from pathlib import Path
from collections import Counter,defaultdict
from statistics import fmean,stdev
from functools import lru_cache
import replay_abc as frozen
import core as c,ledger as led,selection,readout,candidates
from core import env,base,read,write,HERE,OLD
import metrics_abc as met
import numpy as np
assert Path(frozen.__file__).resolve()==HERE/'replay_abc.py'
DATA=HERE/'tables'
F=met.F
METHODS=['set','opt','start','wide','random','match','top','raw','same','actual']
CONTRASTS=[('set','opt'),('actual','opt'),('wide','set'),('wide','opt'),('set','random'),('match','top'),
           ('match','raw'),('match','set'),('set','same'),('set','start'),('opt','start'),('random','start')]
def save(name,rows):
    rows=list(rows)
    if not rows:return
    DATA.mkdir(exist_ok=True)
    path=DATA/(name+'.csv')
    tmp=path.with_suffix('.writing')
    with tmp.open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        for z in rows:
            assert set(z)==set(rows[0]),(name,z.keys(),rows[0].keys())
            w.writerow({k:(round(float(v),8) if isinstance(v,(float,np.floating)) else v)for k,v in z.items()})
    tmp.replace(path)
def pre(q,prefix):
    return {prefix+k:v for k,v in q.items()}
def ready():
    return {b:[s for s in c.SEEDS if (base(s)/'test'/f'b{b}.json').exists()]for b in c.BUDGETS}
@lru_cache(4096)
def load(s,tag):
    return read(c.cached(s,tag))
def curve(book):
    rows=[]
    for s,k,b in frozen.jobs():
        for p in book.stream(s,k,b):
            q={key:v for key,v in p.items()if key not in ('receipts','retained','attempts')}
            retained=p['retained']
            recs=[[load(s,t)for t in tm]for tm in retained]
            docs=[g[0]['skill']for g in recs]
            assert all(all(it['skill']==m[0]['skill']for it in m)for m in recs)
            ztags=[row['tag']for group in recs for row in group]
            q['retained_unique']=len(set(docs))
            q['retained_keys']='|'.join(t.removeprefix(f'impl/train/{s}/')for t in ztags)
            for split in ('selection','design'):
                arr=met.grouped([[r[split] for r in group]for group in recs])
                q.update(pre(met.snapshot(arr),split+'_'))
            # A raw child may be reused at several stages. It counts once in each proposal that names it.
            attempted=[load(s,t)['selection']for t in p['attempts']]
            q['attempts_scored']=len(attempted)
            q['attempt_mean']=float(np.mean(attempted)) if attempted else ''
            q['invalid_attempt_scores']=int(np.sum(np.asarray(attempted)==-100))
            prog=[[frozen.lookup(s,t) for t in g]for g in retained]
            if all(obj is not None for group in prog for obj in group):
                arr=np.array([[r['scores']for r in g]for g in prog]).reshape(3,len(prog[0]),3,40)
                q.update(pre(met.snapshot(arr),'progress_'))
            else:
                for key in met.snapshot(np.zeros((3,1,3,40))):q['progress_'+key]=''
            rows.append(q)
    return rows
def costing(s,b,k,plan,refs,book,pay):
    cost,train,test=book.cost(plan,refs,k)
    pay.update(train|test)
    return {**cost,'shared_older':sum(u[0]=='.'for u in train)}
def tabulate(book,complete):
    scores=[];families=[];slots=[];cost=[];maps=[];changes=[];cells=[]
    arrays={};pay=set();front=defaultdict(dict)
    for b,seeds in complete.items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            assert plan['seed']==s and plan['opportunities']==b
            assert set(METHODS)==set(refs)
            # Reverify original exported documents, independent of any test results
            assert selection.selections(s,b)==plan
            for k in METHODS:
                ident=dict(seed=s,budget=b,method=k)
                D=plan['docs'][k]
                cost.append(dict(**ident,**costing(s,b,k,plan,refs,book,pay)))
                x=np.array([[bank[t]['scores']for t in group]for group in refs[k]])
                w=np.array([[bank[t]['selection']for t in group]for group in refs[k]])
                for slot,group in enumerate(refs[k]):
                    assert all(load(s,t)['skill']==D[slot] for t in group)
                out,detail=met.evaluate(x,w)
                out.update(distinct=len(set(D)))
                arrays[b,s,k]=x.reshape(3,3,3,40)
                scores.append(dict(**ident,**out))
                front[b,s][k]=out
                panel=c.panel()
                for i,f in enumerate(F):
                    metrics,z=detail[i]
                    families.append(dict(**ident,problem=f,**metrics))
                    for j in range(3):
                        id_=plan['ids'][k][j].split('/')[-1] if k=='opt' else plan['ids'][k][j]
                        slots.append(dict(**ident,problem=f,slot=j+1,member=id_,text_id=env.digest(D[j])[:24],characters=len(D[j]),
                            avg=float(z['value'][j].mean()),selection=float(w[j,:,i::3].mean()),wins=int(z['win'][j].sum()),
                            strict_3=int(z['strict'][j].sum()),drop=float(z['leave'][j].mean()),failed=int(z['failed'][j].sum())))
                    for u in range(40):
                        p=panel[i*40+u]
                        assert p['family']==f
                        maps.append(dict(**ident,problem=f,instance=p['id'],group=p['group'],size=int(p['size']),
                             **{f'slot_{j+1}':float(z['value'][j,u]) for j in range(3)},best=float(z['best'][u]),
                             winner=int(z['win'][:,u].argmax()+1)if z['win'][:,u].any()else 0,
                             strict_repeat_winner=int(z['strict'][:,u].argmax()+1)if z['strict'][:,u].any()else 0,
                             margin=float(z['leave'][:,u].sum()),held=float(z['held'][u]),failures=int(z['failed'][:,u].sum())))
                    for v in range(4):
                        lab=panel[i*40+v]
                        cells.append(dict(**ident,problem=f,group=lab['group'],size=int(lab['size']),
                           set=float(z['best'][v::4].mean()),fixed=float(z['value'][:,v::4].mean(1).max()),
                           held_set=float(z['held'][v::4].mean()),failures=int(z['failed'][:,v::4].sum())))
            for a,h in CONTRASTS:
                changes.append(dict(seed=s,budget=b,first=a,second=h,
                    **{'d_'+k:front[b,s][a][k]-front[b,s][h][k] for k in met.KEYS},
                    **pre(met.no_fail(arrays[b,s,a],arrays[b,s,h]),'complete_case_')))
    assert len(scores)==len(cost) and len(families)==len(scores)*3 and len(maps)==len(scores)*120
    for name,records in [('scores',scores),('family',families),('slots',slots),('maps',maps),('resources',cost),
                         ('differences',changes),('cells',cells)]:
        save(name,records)
    return front,arrays,pay
def compare(complete,arrays,front,boot):
    rows=[];contrasts=[];families=[]
    for b,seeds in complete.items():
        if not seeds:continue
        for k in METHODS:
            stats=[front[b,s][k]for s in seeds]
            out={m:(sum if m in met.COUNTS else fmean)(p[m]for p in stats)for m in stats[0]}
            more=np.array([arrays[b,s,k].mean(1)for s in seeds])
            summary=met.best(more)
            for i,f in enumerate(F):
                for name in ['set','fixed','gain']:out[f+'_'+name]=float(summary[name][:,i].mean())
            assert all(abs(out[v]-summary[v].mean())<1e-8 for v in ('set','fixed','gain'))
            rows.append(dict(budget=b,n=len(seeds),method=k,**out))
        for a,h in CONTRASTS:
            arr={k:np.array([arrays[b,s,k].mean(1)for s in seeds])for k in (a,h)}
            crossed=met.crossed(arr[a],arr[h],seed=11566+b)if boot and len(seeds)>=3 and (a,h)in [CONTRASTS[j]for j in [0,2,4,5,8]]else {}
            for j,sid in [('all',seeds),('prior',[s for s in seeds if s in c.OLD_SEEDS]),('new',[s for s in seeds if s in c.NEW_SEEDS])]:
                if not sid:continue
                for metric in ('set','gain','fixed','held_set','held_fixed','held_gain','blind','mean_slot'):
                    delta=[front[b,s][a][metric]-front[b,s][h][metric] for s in sid]
                    lo,hi=crossed.get(metric,('','')) if j=='all' else ('','')
                    contrasts.append(dict(budget=b,cohort=j,first=a,second=h,metric=metric,
                                         **met.paired(delta),crossed_lo=lo,crossed_hi=hi))
            for fidx,f in enumerate(F):
                left,right=met.best(arr[a]),met.best(arr[h])
                for name in left:
                    z=left[name][:,fidx]-right[name][:,fidx]
                    families.append(dict(budget=b,problem=f,first=a,second=h,metric=name,**met.paired(z)))
    save('summary',rows);save('paired',contrasts);save('by_family_paired',families)
    return rows,contrasts
def physical(book,pay):
    # Actual response counts, with full incremental or partial spend, plus attributable historical overlap.
    count=[]
    for s in c.SEEDS:
        src=led.norm(base(s))
        for phase in ['train','readout']:
            all_rows={k for k,r in book.ledger.items() if k[0]==src and r['arm'].endswith('/'+phase)}
            left=all_rows-pay
            count.append(dict(seed=s,phase=phase,**led.attach('',book.charge(all_rows)),
                              unassigned=len(left),unassigned_tokens=book.charge(left)['tokens']))
    save('physical_new',count)
    linked=book.charge({key for key in pay if key[0]=='.'})
    print('Historical shared spend physically reused once',linked['tokens'],'tokens, new',sum(o['tokens']for o in count),
          'tokens, not assigned to completed cells',sum(o['unassigned']for o in count),'calls.')
    return count
def run(boot=False,final=False):
    os.nice(8)
    if shutil.disk_usage(HERE).free<40.25*2**30:raise RuntimeError('Storage guard')
    complete=ready()
    c.verify()
    book=led.Book()
    book.verify_archive()
    lines=curve(book)
    save('paths',lines)
    print('Measured paths',len(lines),'checkpoints,',sum(r['progress_set']!=''for r in lines),'rescored.')
    print('Paired blocks',complete)
    if not any(complete.values()):
        physical(book,set())
        return
    front,arrays,pay=tabulate(book,complete)
    rows,tests=compare(complete,arrays,front,boot)
    totals=physical(book,pay)
    for r in rows:
        print(r['budget'],r['n'],r['method'],*(round(r[k],3)for k in ('set','fixed','gain','held_set','held_gain','blind','failures')))
    for r in tests:
        if r['cohort']=='all' and r['metric']in ('set','gain') and (r['first'],r['second'])==('set','opt'):
            print('Paired',r['budget'],r['metric'],round(r['mean'],3),r['wins'],r['ties'],r['losses'])
    if final:
        assert boot and all(len(v)==len(c.SEEDS)for v in complete.values())
        assert all(z['unassigned']==0 for z in totals)
        assert all(row['progress_set']!=''for row in lines)
        assert len(lines)==len(c.SEEDS)*(24*3+6+12+24)
        assert all(read(HERE/'readout.lock.json')[nm]==c.sha(HERE/nm)for nm in ['readout.py','selection.py','readout-plan.md'])
        print('All planned cells, locks, budget prefixes, receipts and replay outcomes verified.')
if __name__=='__main__':run('--boot'in sys.argv,'--final'in sys.argv)
