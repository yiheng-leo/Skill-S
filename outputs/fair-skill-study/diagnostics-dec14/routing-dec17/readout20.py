"""Test readout. Uses frozen documents and an independent role namespace."""
from account import *
import numpy as np
from metrics_abc import per_family
def freeze(s):
    close_equal(s)
    plans={'equal':dict(set=21,opt=21)}
    if s.seed!=SEEDS[0]:
        d=read(s.p/'match.json');assert d['complete']and d==decision(s)
        plans['tokens']=d['chosen']
    refs={};docs={};jobs={}
    for scope,p in plans.items():
        for m in METHODS:
            view=m+'-'+str(p[m])
            names=checkpoint(s,m,p[m])['docs']
            occ=Counter()
            refs[view]=[];docs[view]=names
            for text in names:
                tags=[]
                for rep in range(REPS):
                    j=3*occ[text]+rep
                    tag=s.tag(j,text,'readout')
                    job=[j,text]
                    assert jobs.setdefault(tag,job)==job
                    tags.append(tag)
                refs[view].append(tags)
                occ[text]+=1
            assert len(set(sum(refs[view],[])))==9
    return seal(s.p/'freeze.json',dict(plans=plans,docs=docs,refs=refs,jobs=jobs,
            panel=digest(TEST),config=digest(read(ROOT/'design.json'))))
def evaluate_test(s,rec):
    result={}
    for f in F:
        winner=max(rec['trials'][f],key=c.inner.key)
        assert rec['selected'][f]==winner['iteration']
        assert rec['sources'][f]==(winner['source']if any(v>-100 for v in winner['design'])else '')
        z=s.db.score(rec['sources'][f],'test',f)
        for item,row in zip(CASES['test'][f],z['raw'],strict=True):
            if 'cost'in row:assert abs(env.evaluation.replay_cost(item,row['actions'])-row['cost'])<1e-10
        result[f]=dict(scores=z['scores'],errors=[[i,v['error']]for i,v in enumerate(z['raw'])if 'error'in v])
    return dict(tag=rec['tag'],selection=rec['selection'],selected=rec['selected'],implementation=digest(rec),results=result)
def readout(s):
    f=freeze(s);jobs=f['jobs']
    order=sorted(jobs)
    random.Random(s.seed+2220).shuffle(order)
    file=s.p/'readout.json'
    if file.exists():return read(file)
    guard()
    def work(t):
        j,doc=jobs[t]
        r=s.impl(j,doc,'test','readout')
        assert r['skill']==doc and r['tag']==t
        return t,evaluate_test(s,r)
    with ThreadPoolExecutor(6)as pool:results=dict(pool.map(work,order))
    return seal(file,dict(results=results,stamp=digest(f)))
def view(s,name):
    f=read(s.p/'freeze.json');res=read(s.p/'readout.json')
    assert res['stamp']==digest(f) and f['panel']==digest(TEST)
    blocks=f['refs'][name];v=res['results']
    assert all([z in v for b in blocks for z in b])
    a=np.array([[[v[t]['results'][fam]['scores']for fam in F]for t in b]for b in blocks],float)
    w=np.array([[[v[t]['selection'][k::2]for k in range(2)]for t in b]for b in blocks],float)
    assert a.shape==(3,3,2,40)and w.shape==(3,3,2,12)and np.isfinite(a).all()
    return a,w
def measures(a,w,invalid=-100):
    assert invalid in (0,-100)
    data=np.where(a==-100,invalid,a)
    result={}
    for k,f in enumerate(F):
        x=data[:,:,k];val=w[:,:,k]
        values,info=per_family(x,val)
        values={ky:(int(y)if isinstance(y,np.integer)else float(y))for ky,y in values.items()}
        values.update(failures=int((a[:,:,k]==-100).sum()),failed_programs=int((a[:,:,k]==-100).any(-1).sum()))
        # Independent implementation in explicit Python loops. Do not take a max over draws.
        rows=[[fmean(x[j,r,i]for r in range(3))for i in range(40)]for j in range(3)]
        fixed=max(map(fmean,rows));best=fmean(max(v)for v in zip(*rows))
        assert abs(values['set']-best)<1e-8 and abs(values['fixed']-fixed)<1e-8
        assert abs(values['gain']-best+fixed)<1e-8
        result[f]=values
    cnt={'failures','failed_programs','strict','any_strict','no_clean_option'}
    result['all']={k:(sum if k in cnt else fmean)(result[f][k] for f in F) for k in result[F[0]]}
    return result
def testcost(s,name):
    f=read(s.p/'freeze.json')
    tags=set(sum(f['refs'][name],[]));assert len(tags)==9
    data=Counter()
    for tag in tags:
        n,p,o,l=s.db.one("select count(*),sum(ip),sum(op),sum(finish='length') from api where path>=? and path<?",(tag+'/',tag+'0'))
        assert n==H*2
        data.update(test_calls=n,test_input=p,test_output=o,test_length=l,test_tokens=p+o)
    return dict(data)
def run(seed,start):
    os.nice(10)
    import capacity
    capacity.apply()
    s=Study(seed,start).enable()
    readout(s)
    frozen=read(s.p/'freeze.json')
    views={name:{str(p):measures(*view(s,name),invalid=p)for p in (-100,0)}for name in frozen['refs']}
    seal(s.p/'results.json',dict(scores=views,test_cost={name:testcost(s,name)for name in views}))
    print('Finished independent readout',seed,start,list(views),flush=True)
if __name__=='__main__':run(int(sys.argv[1]),sys.argv[2])

