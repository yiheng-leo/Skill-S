"""Diagnostic only. Load the first reported priority formula in each of three published EoH-S runs.
The public reference repository stays separate. No imported code, eval or pickle loading.
Use the same streams as tasks.py and compare one versus many unoccupied bins.
"""
import os
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[k]='1'
import ast,operator,sys,statistics
from pathlib import Path
from hashlib import sha256
import numpy as np
import scoring as sc
import trial as t
import tasks

ROOT=Path(os.environ.get('SKILL_S_REFERENCES',Path(__file__).resolve().parents[4]/'references'))/'EoH-S'
LABELS=['best_fit','run1','run2','run3']
PINS=['ed70367629e5e6088df7b699b81b74a2e5ada70ef11ec5311e75988824ee6b4a',
      '3397f671cdd9027a3e9259ac7035f239cea1a0640fa538f420821b2768d57a77',
      'f8afe3d2d11f79eac8924d1d2ca80f4b77ad0066a2fb7e176f9872e6c51799fb']
OP={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.Pow:operator.pow,
    ast.BitAnd:operator.and_,ast.Eq:operator.eq,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.LtE:operator.le,
    ast.USub:operator.neg,ast.Invert:operator.invert}
FUN={k:getattr(np,k)for k in ('power','log1p','sin','cos','abs','percentile','exp','tanh','sqrt','floor','maximum','any','where','mean','median')}
def expr(node):
    if type(node)==ast.Constant:
        assert type(node.value)in (float,int)
        return lambda _r:node.value
    if type(node)==ast.Name:
        return lambda r:r[node.id]
    if type(node)==ast.Attribute:
        assert node.value.id=='np'
        return lambda _r:{'pi':np.pi,'inf':np.inf}[node.attr]
    if type(node)==ast.UnaryOp:
        u,v=OP[type(node.op)],expr(node.operand)
        return lambda r:u(v(r))
    if type(node)==ast.BinOp:
        u,a,b=OP[type(node.op)],expr(node.left),expr(node.right)
        return lambda r:u(a(r),b(r))
    if type(node)==ast.Compare:
        assert len(node.ops)==len(node.comparators)==1
        u,a,b=OP[type(node.ops[0])],expr(node.left),expr(node.comparators[0])
        return lambda r:u(a(r),b(r))
    if type(node)==ast.Subscript:
        a,b=expr(node.value),expr(node.slice)
        return lambda r:a(r)[b(r)]
    if type(node)==ast.Call:
        assert not node.keywords and node.func.value.id=='np'
        u=FUN[node.func.attr]
        v=list(map(expr,node.args))
        return lambda r:u(*(e(r)for e in v))
    if type(node)==ast.IfExp:
        a,b,c=expr(node.test),expr(node.body),expr(node.orelse)
        return lambda r:b(r)if a(r)else c(r)
    raise ValueError(type(node))
def formula(i):
    f=ROOT/'heuristics'/'obp_heuristics'/f'eohs_run{i}_top10.py'
    txt=f.read_bytes()
    assert sha256(txt).hexdigest()==PINS[i-1]
    func=ast.parse(txt.decode().split('# Function 2 -')[0]).body[0]
    assert type(func)==ast.FunctionDef and func.name=='priority'
    assert len(func.body)<48 and type(func.body[-1])==ast.Return
    items=[]
    for line in func.body[:-1]:
        assert type(line)==ast.Assign and len(line.targets)==1
        dest=line.targets[0]
        if type(dest)==ast.Name:
            items.append((dest.id,None,expr(line.value)))
        else:
            assert type(dest)==ast.Subscript and dest.value.id=='scores'
            items.append(('scores',expr(dest.slice),expr(line.value)))
    give=expr(func.body[-1].value)
    def priority(item,bins):
        r={'item':item,'bins':bins}
        for nm,idx,action in items:
            if idx is None:r[nm]=action(r)
            else:r[nm][idx(r)]=action(r)
        return give(r)
    return priority

def place(stream,priority,multi):
    n=len(stream['items'])
    cap=stream['capacity']
    free=np.full(n,cap,dtype=np.int64)
    occupied=0
    choices=[]
    for item in stream['items']:
        a=free if multi else free[:occupied+1]
        idx=np.flatnonzero(a>=item)
        b=a[idx]
        v=priority(item,b)
        assert v.shape==b.shape and np.isfinite(v).all()
        j=int(idx[int(np.argmax(v))])
        if free[j]==cap:
            # Both representations use the first unopened bin among equal open choices.
            assert j==occupied
            occupied+=1
        free[j]-=item
        choices.append(j)
    assert min(free)>=0 and int(free.sum())+sum(stream['items'])==n*cap
    assert occupied==int((free<cap).sum())
    return occupied,choices
def streams():
    for item in t.c.panel()[80:]:
        yield 'ABC',str(item['id']),item
    for a in (1,3,5):
        for b in (5,10,20,40,80):
            for r in range(4):
                seed=int(t.env.digest(['long-weibull-check-v1',a,b,r])[:12],16)
                last=[]
                for n in (64,200,1000):
                    case=t.env.benchmarks.bin_packing(n,seed=seed,shape=a,scale=b)
                    assert case['items'][:len(last)]==last
                    last=case['items']
                    yield 'grid-'+str(n),str(seed),case
def methods():
    return dict(zip(LABELS,[lambda item,bins:item-bins]+[formula(i) for i in (1,2,3)]))
def check():
    assert __debug__
    p=methods()
    assert len(list(streams()))==220
    for q in ([45,55,16,5,79],[2]*12,[55,10,33,67,45,90],[100]*8,[60,35,10,45,7,2,4,8,20,75,23]):
        z=dict(family='bp',items=q,capacity=100)
        for label,fn in p.items():
            wrap=lambda x,v:fn(x,np.asarray(v))
            assert place(z,fn,False)[0]==t.env.evaluation.objective(z,wrap)
            if label in ('best_fit','run3'):
                assert place(z,fn,True)==place(z,fn,False)
    # Assuming any item is positive, each reviewed rule gives exact-fit first.
    for k,fn in p.items():
        for x in (1,17,35,54,99):
            assert np.argmax(fn(x,np.array([100,x,x+1,100])))==1
    print('Checked published expressions, tie handling and identical legal actions in toy examples.')
def run():
    t.c.inner.D=t.HERE
    check()
    p=methods()
    raw=[];out=[]
    for g,key,z in streams():
        t.guard()
        both={}
        with t.c._lock_file(t.env.ROOT/'locks'/'cpu'):
            for interface,names in (('one',False),('all',True)):
                both[interface]={k:place(z,fn,names)for k,fn in p.items()}
        for k in ('best_fit','run3'):assert both['one'][k]==both['all'][k]
        assert both['one']['best_fit'][0]==t.env.evaluation.reference_cost(z)
        changes={}
        for k in LABELS:
            a,b=both['one'][k],both['all'][k]
            changes[k+'_choices_change']=int(a[1]!=b[1])
            changes[k+'_count_change']=int(a[0]!=b[0])
        for it,values in both.items():
            raw.append(dict(group=g,case=key,interface=it,n=len(z['items']),shape=z['shape'],scale=z['scale'],
                            **{k:v[0]for k,v in values.items()},**changes))
    assert len(raw)==440
    sc.out('published_packing_cases',raw)
    for g in ('ABC','grid-64','grid-200','grid-1000'):
        for mode in ('one','all'):
            rows=[r for r in raw if r['group']==g and r['interface']==mode]
            res=tasks.scores(rows,LABELS)
            changes={k:sum(x[k]for x in rows)for k in raw[0]if k.endswith('change')}
            # Oracle using only the three preselected published formulas.
            only=statistics.fmean(100*(x['best_fit']/min(x[k]for k in LABELS[1:])-1)for x in rows)
            out.append(dict(group=g,interface=mode,**res,**changes,public_only=only,
                            fewer=sum(x['best_fit']>min(x[k]for k in LABELS[1:])for x in rows),
                            more=sum(x['best_fit']<min(x[k]for k in LABELS[1:])for x in rows)))
            print(g,mode,'#better',res['beats_reference'],'individual',[round(res[k],3)for k in LABELS[1:]],'3-rule mean',round(only,3), 'count change',[changes[k+'_count_change']for k in LABELS[1:]])
    sc.out('published_packing_summary',out)

if __name__=='__main__':
    if '--check'in sys.argv:check()
    else:run()

