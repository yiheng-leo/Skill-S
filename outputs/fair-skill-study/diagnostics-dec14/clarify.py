"""Prospective matched conditional-instruction test, independent of the older traces."""
from inner import *
from collections import Counter
seeds=list(range(91701,91725))
base=skills['B-strict']
texts={'old':base, 'clear':base+"""
Implementation check before returning code. Only use the depot-only shortcut when the function signature contains demands. If the signature has no demands, evaluate full continuations at EVERY decision, including away from the depot. For an arriving item, the fresh bin's capacity IS in the copied list used to compute gaps. But the fresh index must NEVER compete in the minimization if a used bin fits. Its zero OUTPUT priority is assigned AFTER minimization."""}
def canonical(current,depot,unvisited,*args):
    limited=len(args)==3
    if limited:left,demand,d=args
    else:d,=args
    if limited and current!=depot:return min(unvisited,key=lambda k:(d[current][k],k))
    def cost(j):
        pending=list(unvisited);pending.remove(j)
        pos=j;value=2*d[current][j]
        if limited:remaining=left-demand[j]
        while pending:
            opts=[k for k in pending if not limited or demand[k]<=remaining]
            if not opts:
                assert pos!=depot
                value+=d[pos][depot];pos=depot;remaining=left
                continue
            k=min(opts,key=lambda n:(d[pos][n],n))
            value+=d[pos][k];pos=k;pending.remove(k)
            if limited:remaining-=demand[k]
        return (value+d[pos][depot],j)
    return min(unvisited,key=cost)
def binscore(x,bins):
    if len(bins)==1:return [0]
    def g(i):
        a=list(bins)+[0];a[i]-=x;a.sort()
        return max(y-x0 for x0,y in zip(a,a[1:])),bins[i]-x,i
    j=min(range(len(bins)-1),key=g)
    return [int(k==j) for k in range(len(bins))]
def target(fi):
    return [100*(env.evaluation.reference_cost(case)/env.evaluation.objective(case,binscore if fi==2 else canonical)-1)
            for case in env.CASES['selection'][fi::3]]
def trial(job):
    s,a,f=job
    dest=D/'clarify'/f'{s}-{a}-{f}.json'
    if dest.exists():return read(dest)
    z=[]
    for k in [1,2]:
        v=one(texts[a],f,f'clarify/{s}/{a}/{f}/{k}',int(env.digest(['clarity',s,f,k])[:7],16),z[-1] if z else None)
        z.append(v)
    j=max((0,1),key=lambda i:key(z[i]))
    t=z[j]
    v=env.scored(t['source'] if any(x>-100 for x in t['design']) else '','selection',f)['scores']
    out=dict(seed=s,arm=a,family=f,chosen=j+1,selection=v,design=[row['design'] for row in z])
    save(dest,out)
    return out
def summarize():
    results={}
    for i,f in enumerate(F):
        t=target(i)
        r={'reference':st.mean(t)}
        scores={}
        for a in texts:
            z=[read(D/'clarify'/f'{s}-{a}-{f}.json') for s in seeds]
            v=[row['selection'] for row in z]
            m=[st.mean(row) for row in v]
            scores[a]=m
            r[a]=dict(mean=st.mean(m),sd=st.stdev(m),worst=min(m),best=max(m),errors=sum(-100 in row for row in v),
              matches=sum(max(abs(x-y) for x,y in zip(row,t))<1e-8 for row in v),counts=Counter(round(x,5) for x in m))
        diff=[b-a for a,b in zip(scores['old'],scores['clear'])]
        r['paired']=dict(diff=diff,mean=st.mean(diff),sd=st.stdev(diff),win=sum(v>1e-8 for v in diff),loss=sum(v< -1e-8 for v in diff))
        results[f]=r
    save(D/'clarify-result.json',results)
    print(json.dumps(results),flush=True)
def main():
    connect();(D/'clarify').mkdir(exist_ok=True)
    lock(D/'clarify-plan.json',dict(seeds=seeds,texts=texts,N=2,reference=[target(i) for i in range(3)],hash=env.digest(Path(__file__).read_text()),
        primary='Paired selection panel scores, between-search sample SD and score-vector match to literal rule. Matching scores cannot establish matching actions. All draws included. No change to outer skills.'))
    jobs=[]
    for s in seeds:
        p=[(s,a,f) for a in texts for f in F]
        random.Random(s).shuffle(p);jobs.extend(p)
    with ThreadPoolExecutor(3) as pool:
        for i,row in enumerate(pool.map(trial,jobs)):
            if i%6==5:print('completed',row['seed'],flush=True)
    summarize()
if __name__=='__main__':
    with (D/'clarity.lock').open('a') as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
