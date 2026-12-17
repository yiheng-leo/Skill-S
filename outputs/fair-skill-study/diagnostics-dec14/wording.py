"""Secondary controls. All decisions written before the first call."""
from inner import *
from itertools import product
from statistics import fmean as mean
from collections import Counter
from assess import write
root=D/'words'
arms=['strict','drop','flex']
texts={v:skills[v] for v in ('A-strict','B-strict','A-flex','B-flex')}
for x in 'AB':
    texts[x+'-drop']=texts[x+'-strict'].replace(strict+' ','')
    assert len(texts[x+'-strict'])-len(texts[x+'-drop'])==len(strict)+1
def initial(s,x,f):
    return read(D/'pilot'/str(s)/(x+'-strict')/(f+'.json'))[0]
def assess_one(v,f):
    return env.scored(v['source'] if any(t>-100 for t in v['design']) else '','selection',f)['scores']
def branch(job):
    s,x,f,arm=job
    name=f'same-first/{s}/{x}-{arm}/{f}'
    path=root/(name+'.json')
    if path.is_file():return
    t=initial(s,x,f)
    n=int(env.digest(['d14-same-first',s,x,f])[:7],16)
    u=one(texts[x+'-'+arm],f,'words/'+name,n,t)
    u.update(h1=env.digest(t),selection=assess_one(u,f),choose2=key(u)>key(t),request_seed=n)
    write(path,u)
def removal(job):
    s,x,f,end=job
    name=f'drop/{s}/{x}/{f}'
    p=root/(name+'.json')
    z=read(p) if p.exists() else []
    for h in range(len(z)+1,end+1):
        n=int(env.digest(['d14-inner-matched',s,f,h])[:7],16)
        t=one(texts[x+'-drop'],f,'words/'+name+'/'+str(h),n,z[-1] if z else None)
        z.append(t)
        w=max(range(h),key=lambda i:key(z[i]))
        t.update(kept=w+1,selection=assess_one(z[w],f))
        write(p,z)
def measure():
    from pilot_scores import tree
    report={}
    for arm in arms:
        details=[]
        for s,x,f in product(NUMS,'AB',F):
            u=read(root/f'same-first/{s}/{x}-{arm}/{f}.json')
            t=initial(s,x,f)
            assert env.digest(t)==u['h1']
            a=mean(t['selection']);b=mean(u['selection'])
            details.append(dict(seed=s,text=x,problem=f,kept2=u['choose2'],different_ast=tree(t['source'])!=tree(u['source']),
              different_scores=t['design']!=u['design'],errors=-100 in u['design'],change=b-a,retained_change=b-a if u['choose2'] else 0))
        report[arm]=dict(counts={k:sum(r[k] for r in details)for k in ('kept2','different_ast','different_scores','errors')},
            direct_mean=mean(r['change']for r in details),retained_mean=mean(r['retained_change']for r in details),pairs=details)
        print(arm,report[arm]['counts'],report[arm]['direct_mean'],report[arm]['retained_mean'],flush=True)
    write(root/'same-first.json',report)
def main():
    root.mkdir(exist_ok=True)
    connect()
    z=dict(texts=texts,model=env.MODEL,blocks=NUMS,wording=env.digest(Path(__file__).read_text()),
     plan='Exploratory extension specified after seeing early 2-draft trials. All A/B × 3 tasks × 5 initial strict first drafts are fixed, then one revision per instruction. Same code and feedback, paired new seed across arms. Randomize call order. Primary is change in the design vector; secondary raw and retained selection gain, invalid count, distinct syntax trees. A difference in source alone cannot establish changed behavior. Separately repeat the matched 20-draft trajectories with the imperative sentence removed throughout. Compare to both original arms. Later collection window is a limitation. No further prompt tuning within these trials.')
    lock(root/'design.json',z)
    jobs=list(product(NUMS,'AB',F,arms))
    random.Random(1182).shuffle(jobs)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(branch,jobs));measure()
        jobs=list(product(NUMS,'AB',F));random.Random(2291).shuffle(jobs)
        for i in (2,5,10,20):
            list(pool.map(removal,[(*j,i) for j in jobs]))
            print('removal through',i,flush=True)
    lock(root/'finished.json',dict(branch=90,drop=600))
if __name__=='__main__':
    with (D/'words.lock').open('a') as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
