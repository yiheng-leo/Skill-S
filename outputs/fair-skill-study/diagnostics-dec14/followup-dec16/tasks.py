"""Benchmark sanity checks. These are hand-written reference heuristics, not learned skills.
Official flowshop2.txt seed table is transcribed separately in taillard.csv.
"""
from pathlib import Path
from collections import Counter
from hashlib import sha256
import itertools,csv,statistics,math,random
BASE=Path(__file__).resolve().parent
def taillard(n,m,seed):
    assert 0<seed<2147483647
    # Table generated in machine-major order. Return job-major immutable rows.
    matrix=[[0]*m for j in range(n)]
    for k in range(m):
        for j in range(n):
            z=(16807*seed)%2147483647
            independent=16807*(seed%127773) - 2836*(seed//127773)
            if independent<0:independent+=2147483647
            assert z==independent
            seed=z
            v=1+99*z//2147483647
            assert v==1+int(z/2147483647*99)
            matrix[j][k]=v
    return tuple(tuple(job)for job in matrix)

def official():
    with open(BASE/'taillard.csv')as src:
        rows=list(csv.DictReader(src))
    assert [x['name'] for x in rows]==[f'ta{i:03d}'for i in range(1,31)]
    result={x['name']:taillard(int(x['jobs']),int(x['machines']),int(x['seed'])) for x in rows}
    assert len(set(result.values()))==30
    assert sha256(bytes(t for job in result['ta001']for t in job)).hexdigest()=='640bd83ac22f07f85760d6d34de80e58921bf66299a1dc548e569a2482f1f7f5'
    # Same starting seed in ta014 and ta022, as listed in both versions of flowshop2.txt.
    assert tuple(z[:10]for z in result['ta022'])==result['ta014']
    return result

def duration(t,partial):
    # Always used with a valid prefix or a complete permutation.
    finish=[0]*(len(t[0])+1)
    for j in partial:
        for k,v in enumerate(t[j],start=1):
            finish[k]=max(finish[k],finish[k-1])+v
    return finish[-1]
def makespan(t,order):
    if (not isinstance(order,(tuple,list))or len(t)!=len(order)
        or any(type(x)!=int for x in order)or sorted(order)!=list(range(len(t)))):
        raise ValueError('expected a permutation of all job IDs')
    a=duration(t,order)
    # Independent check using an explicit two-dimensional completion table.
    C={(i,-1):0 for i in range(-1,len(t))}
    for k in range(len(t[0])):
        C[-1,k]=0
        for i,j in enumerate(order):
            C[i,k]=max(C[i-1,k],C[i,k-1])+t[j][k]
    assert a==C[len(t)-1,len(t[0])-1]
    return a

def insertion(t,ranking,last_tie=False):
    order=[]
    for j in ranking:
        options=[order[:i]+[j]+order[i:]for i in range(len(order)+1)]
        if last_tie:options.reverse()
        order=min(options,key=lambda p:duration(t,p))
    return order
def neh(t,last_tie=False):
    return insertion(t,sorted(range(len(t)),key=lambda j:(-sum(t[j]),j)),last_tie)
def opposite(t):
    return list(reversed(neh([row[::-1]for row in t])))
def front(t):
    return insertion(t,sorted(range(len(t)),key=lambda j:(-max(t[j]),j)))
def checks():
    test=((1,4,3),(2,2,2),(4,1,1))
    assert makespan(test,[0,1,2])==11
    for bad in ([1],[1,1,2],[True,0,2],[0,1,3]):
        try:makespan(test,bad)
        except ValueError:pass
        else:raise AssertionError('illegal schedule passed')
    for t in [test,((3,1),(1,3)),((1,),)]:
        for p in itertools.permutations(range(len(t))):
            assert makespan(t,p)==makespan(tuple(j[::-1]for j in t),p[::-1])
    z=official();assert makespan(z['ta001'],neh(z['ta001']))>=1278
    print('Verified flowshop2 generator on 100 published processing times and 30 seeds.',flush=True)
def first_fit(item,bins):return [-i for i in range(len(bins))]
def protect(item,bins):
    # Exact fit first. Discourage leaving positive pieces below a tenth of capacity.
    cap=bins[-1]
    return [-(b-item)-(cap if 0<b-item<cap/10 else 0)-(2*cap if i==len(bins)-1 else 0) for i,b in enumerate(bins)]
def reserve(item,bins):
    # Keep room for large arrivals if only large openings exist and a new bin is an option.
    cap=bins[-1]; n=len(bins)
    return [-(b-item)-(cap if item<cap*.35 and b>cap*.65 and i<n-1 else 0)for i,b in enumerate(bins)]
def scores(rows,keys):
    ref=keys[0]
    n=len(rows)
    byrule={name:statistics.fmean(100*(x[ref]/x[name]-1) for x in rows)for name in keys}
    oracle=statistics.fmean(100*(x[ref]/min(x[name]for name in keys)-1)for x in rows)
    wins={name:sum(x[name]<min(x[k]for k in keys if k!=name) for x in rows)for name in keys}
    return dict(n=n,**byrule,best_single=max(byrule.values()),per_instance=oracle,
                gain=oracle-max(byrule.values()),beats_reference=sum(min(x[k]for k in keys)<x[ref]for x in rows),
                **{f'{k}_only':v for k,v in wins.items()})
def pfsp():
    result=[]
    for name,t in official().items():
        values=dict(neh=neh(t),opposite=opposite(t),longest_op=front(t))
        spans={key:makespan(t,v)for key,v in values.items()}
        result.append(dict(group=f'20x{len(t[0])}',case=name,**spans))
    return result,['neh','opposite','longest_op']

def packing():
    import trial as runner
    env=runner.env
    methods={'best_fit':env.evaluation.best_fit,'first_fit':first_fit,'protect':protect,'reserve':reserve}
    rows=[]
    def one(case,name,group):
        vals={k:env.evaluation.objective(case,v)for k,v in methods.items()}
        assert vals['best_fit']==env.evaluation.reference_cost(case)
        rows.append(dict(group=group,case=name,items=len(case['items']),shape=case['shape'],scale=case['scale'],**vals))
    for case in runner.c.panel()[80:]:one(case,case['id'],'ABC')
    for shape,scale,r in itertools.product([1,3,5],[5,10,20,40,80],range(4)):
        seed=int(env.digest(['long-weibull-check-v1',shape,scale,r])[:12],16)
        for n in (64,200,1000):
            case=env.benchmarks.bin_packing(n,seed=seed,shape=shape,scale=scale)
            one(case,str(seed),f'grid-{n}')
    return rows,list(methods)
def main():
    checks()
    if '--check' in __import__('sys').argv:return
    import scoring
    scoring.t.c.inner.D=BASE
    for name,fn in [('pfsp',pfsp),('packing',packing)]:
        scoring.t.guard()
        data,keys=fn()
        scoring.out(name+'_reference_cases',data)
        result=[]
        for g in dict.fromkeys(row['group']for row in data):
            sub=[row for row in data if row['group']==g]
            result.append(dict(group=g,**scores(sub,keys)))
        if name=='pfsp':result.append(dict(group='all',**scores(data,keys)))
        scoring.out(name+'_reference_summary',result)
        for r in result:
            print(name,' '.join(f'{k}={round(v,3)if isinstance(v,float)else v}' for k,v in r.items()))
if __name__=='__main__':main()

