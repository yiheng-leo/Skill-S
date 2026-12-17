"""Independent-proposal allocation study. No model access in freeze/report.
Use only archived, explicitly budgeted training observations. Store choices before new code.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import trial as t
from trial import HERE,read,write,lock,c,candidates,selection,env,metrics_abc as met
import sys,json,random,subprocess,numpy as np,itertools as it,functools
from pathlib import Path
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from statistics import fmean
import scoring,probe_summary

HOME=HERE/'allocation'
ROLE='breadth_test'
METHODS=['narrow','breadth','repeat','screen','full']
def root(s):
    assert s in c.SEEDS
    return HOME/str(s)

@functools.cache
def panel():
    h=c.assess.make_panel(env.benchmarks,panel_key='allocation-independent-hold-20261216-v1')
    def hsh(v):return env.digest({k:a for k,a in v.items()if k not in ('seed','size','group','id')})
    other=[*env.CASES['design'],*env.CASES['selection'],*c.panel(),*c.panel(1),*t.panel(t.DEV[0]),*t.panel(t.CONF[0])]
    other+=read(c.x.ROOT/'lace-rounds-v1/instances.json')['cases']
    for s in c.OLD_SEEDS:other.extend(c.x.panel(s))
    assert len(h)==len(set(map(hsh,h)))==120 and not set(map(hsh,h))&set(map(hsh,other))
    assert all(v['family']==met.F[j//40]for j,v in enumerate(h))
    return h

def mean(a):
    return (a[...,:84].mean(-1)+a[...,84:].mean(-1))/2
def first(rows,subset):
    by={}
    for i in subset:by.setdefault(rows[i]['doc'],i)
    return list(by.values())
def eligible(rows,m):
    limit=18 if m in ('narrow','repeat')else (30 if m=='screen'else 36)
    shortlist=first(rows,range(limit))
    assert len(shortlist)>=6
    calls=[(i,0)for i in range(limit)]
    if m=='screen':
        chosen=[]
        def rank(k):
            x=rows[k]['y'][0]
            combined=np.stack([rows[z]['y'][0]for z in chosen+[k]]).max(0)
            return (int(np.all(x[:84]>-100)),float(mean(combined)),float(mean(x)),-k)
        for _ in range(6):
            chosen.append(max((i for i in shortlist if i not in chosen),key=rank))
        shortlist=sorted(chosen)
        calls+=[(i,1)for i in shortlist]
    if m in ('full','repeat'):calls+=[(i,1)for i in range(limit)]
    assert len(calls)==dict(narrow=18,full=72).get(m,36)
    return shortlist,calls,limit

def select(rows,m):
    idx,pay,n=eligible(rows,m)
    # One-implementation arms reduce the rule algebraically. Never read a second observation for them.
    depth=int(m not in ('narrow','breadth'))+1
    y=np.array([rows[i]['y'][:depth]for i in idx])
    assert np.isfinite(y).all() and y.shape==(len(idx),depth,120)
    valid=(y[:,:,:84]>-100).all((1,2)).astype(int)
    best=None
    need=min(3,int(valid.sum()))
    for block in it.batched((k for k in it.combinations(range(len(idx)),3) if sum(valid[j]for j in k)==need),128):
        indices=np.asarray(block,dtype=int)
        if depth==1:
            merits=mean(y[indices,0,:].max(1))
            assert np.allclose(merits,selection.scores_batch(y.repeat(2,axis=1),indices))
        else:merits=selection.scores_batch(y,indices)
        individual=mean(y[indices]).mean((1,2))
        for rank,v,z in zip(indices,merits,individual):
            key=(round(float(v),10),round(float(z),10),tuple(-idx[j]for j in rank))
            if best is None or key>best[0]:best=(key,[idx[j]for j in rank])
    value,which=best
    return dict(attempts=n,distinct=len(first(rows,range(n))),finalists=idx,paid=pay,ids=which,training_merit=value[0])

def collect(s):
    pool=candidates.data(s,'random')['members'][:36]
    assert len(pool)==36 and pool[0]['skill']==c.S0
    rows=[]
    for i,m in enumerate(pool):
        request=None
        if i:
            folder,k=m['request'];request=(c.OLD/folder,'requests/'+k+'.json')
            rec=read(request[0]/request[1])
            def check(tag,prompt,system,temperature,max_tokens):
                q=rec['request']
                assert tag==m['proposal_tag'] and q['messages']==[dict(role='system',content=system),dict(role='user',content=prompt)]
                assert q['temperature']==temperature and q['max_tokens']==max_tokens
                return (rec['completion']['choices'][0]['message'].get('content')or'').strip()
            a,b,text=candidates.independent(SimpleNamespace(llm=check,evaluation=env.evaluation),f'set/{s}/{i:02d}')
            assert m['skill']==text and a=='independent' and m['parents']==b
        parts=[]
        for j,k in enumerate(m['cache_tags']):
            assert int(k.split('/')[3])==i*2+j
            imp=read(c.cached(s,k))
            assert imp['skill']==m['skill']and imp['tag']==k
            parts.append(imp['design']+imp['selection'])
        rows.append(dict(doc=m['skill'],y=np.array(parts),request=request,tags=m['cache_tags']))
    return rows

def plan(s):
    rows=collect(s)
    docs={};results={}
    for m in METHODS:
        info=select(rows,m)
        results[m]=info
        docs[m]=[rows[i]['doc']for i in info['ids']]
        assert len(set(docs[m]))==3
        # A hidden-score test. No unseen draw may affect which texts advance.
        redacted=[dict(doc=a['doc'],y=np.full_like(a['y'],np.nan)) for a in rows]
        for i,j in info['paid']:redacted[i]['y'][j]=rows[i]['y'][j]
        assert info==select(redacted,m)
    return dict(seed=s,docs=docs,decision=results,source=env.digest([[r['doc'],r['y'].tolist(),r['tags']]for r in rows]))

def freeze():
    t.verify()
    key=dict(plan=c.sha(HERE/'allocation.md'),code=c.sha(HERE/'allocation.py'),
             base=env.digest(read(HERE/'manifest.json')),panel=env.digest(panel()))
    for s in c.SEEDS:
        folder=root(s)
        folder.mkdir(parents=True,exist_ok=True)
        v=plan(s)
        stored=json.loads(json.dumps(v))
        lock(folder/'fixed.json',stored)
        key[str(s)]=env.digest(stored)
        print(s,'attempts chosen (1-based)',{m:[i+1 for i in v['decision'][m]['ids']]for m in METHODS},'distinct exports',len(set(sum(v['docs'].values(),[]))))
    lock(HOME/'manifest.json',key)
    print('all input digests and non-leakage tests passed',env.digest(key))

def params(s):
    key=read(HOME/'manifest.json')
    assert key['plan']==c.sha(HERE/'allocation.md') and key['code']==c.sha(HERE/'allocation.py')
    assert key['base']==env.digest(read(HERE/'manifest.json'))and key['panel']==env.digest(panel())
    v=read(root(s)/'fixed.json')
    assert key[str(s)]==env.digest(v)
    return v

def jobs(s):
    v=params(s)
    refs={};todo={}
    for m,docs in v['docs'].items():
        refs[m]=[]
        for doc in docs:
            group=[]
            for j in range(3):
                tag=f'impl/{ROLE}/{s}/{j:03d}/'+env.digest(doc)[:24]
                assert todo.setdefault(tag,(j,doc))==(j,doc)
                group.append(tag)
            refs[m].append(group)
    return refs,todo
class Gateway(c.cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir).parts
        assert rel[:4]==('requests','impl',ROLE,self.run_dir.name)
        return super().request(payload,path,kind,'allocation-'+self.run_dir.name+'/readout')
def guard():
    if (HOME/'STOP').exists():raise RuntimeError('Paused')
    t.guard()
def run(s):
    t.verify()
    b=root(s)
    refs,todo=jobs(s)
    with c._lock_file(b/'run.lock'):
        if (b/'done.json').exists():return
        c.inner.D=c.x.D=b
        c.inner.health=c.x.health=guard
        guard()
        env._GW=Gateway(b)
        order=sorted(todo);random.Random(304750+s).shuffle(order)
        def search(k):
            j,doc=todo[k]
            assert c.BASEIMPL(s,ROLE,j,doc)['tag']==k
        with ThreadPoolExecutor(2)as group:
            for i,_ in enumerate(group.map(search,order)):
                if i%6==0:print(s,'developed',i+1,len(order),flush=True)
        for k in order:
            guard()
            dest=b/'cases'/(env.digest(k)+'.json')
            if dest.exists():continue
            row=read(b/(k+'.json'))
            vals,errors=c.assess.score_draw(row['sources'],panel(),env,output=HOME/'evaluation')
            assert len(vals)==120 and len(errors)==vals.count(-100)
            write(dest,dict(tag=k,stamp=env.digest(row),scores=vals,selection=row['selection'],errors=errors))
        lock(b/'done.json',dict(seed=s,refs=refs))
        print('done',s,len(order))
def generate(s):
    b=root(s);ref,todo=jobs(s)
    assert read(b/'done.json')==dict(seed=s,refs=ref)
    v=params(s)
    assert json.loads(json.dumps(plan(s)))==v
    rows=collect(s)
    costs=probe_summary.ledger(b)
    ledgers={}
    seen=set()
    data={}
    for k,(j,doc) in todo.items():
        r=read(b/(k+'.json'))
        z=read(b/'cases'/(env.digest(k)+'.json'))
        assert r['skill']==doc and z['stamp']==env.digest(r) and z['tag']==k
        keys=[]
        for f in met.F:
            for n in (1,2):
                p=f'requests/{k}/inner/{f}/{n}.json'
                keys.append(p)
                q=read(b/p)['request']
                assert p in costs and q['seed']==c.x.evalseed(s,ROLE,j,f,n)
                assert q['messages'][-1]['content']==c.inner.prompt(doc,f,r['trials'][f][0]if n==2 else None)
        seen.update(keys)
        data[k]={**z,'calls':keys}
    assert seen==set(costs)
    totals=probe_summary.tokens(costs,costs)
    out=[]
    for m,grid in ref.items():
        u=v['decision'][m]
        train=[rows[i]['request']for i in range(1,u['attempts'])]
        for i,j in u['paid']:
            tag=rows[i]['tags'][j]
            train.extend((c.cached(s,tag).parents[4],f'requests/{tag}/inner/{f}/{n}.json')for f in met.F for n in (1,2))
        tok=0
        for folder,p in train:
            if folder not in ledgers:ledgers[folder]=probe_summary.ledger(folder)
            item=ledgers[folder][p]
            tok+=item['input_tokens']+item['output_tokens']
        assert len(train)==len(set(train))==(u['attempts']-1+6*len(u['paid']))
        test=probe_summary.tokens([k for g in grid for tag in g for k in data[tag]['calls']],costs)
        assert test['calls']==54
        x,w=[np.array([[data[tag][name]for tag in g]for g in grid])for name in ('scores','selection')]
        a,fs=met.evaluate(x,w)
        out.append(dict(seed=s,method=m,proposals=u['attempts'],distinct=u['distinct'],draws=len(u['paid']),train_calls=len(train),train_tokens=tok,
                         test_tokens=test['total_tokens'],tokens=tok+test['total_tokens'],**a,**{f+'_set':ff[0]['set'] for f,ff in zip(met.F,fs)}))
    return out,dict(seed=s,**totals)
def report():
    ids=[s for s in c.SEEDS if (root(s)/'done.json').exists()]
    if '--final'in sys.argv:assert ids==list(c.SEEDS)
    if not ids:return print('pending')
    raw=[];cost=[]
    for s in ids:
        a,b=generate(s)
        raw+=a;cost.append(b)
    avg=list(scoring.subsets(raw,('method',)))
    index={(r['seed'],r['method']):r for r in raw}
    paired=[]
    for a,b in [('breadth','repeat'),('screen','repeat'),('screen','breadth'),('repeat','narrow'),('full','breadth'),('full','repeat'),('breadth','narrow')]:
        for k in (*met.KEYS,'train_tokens','tokens'):
            paired.append(dict(first=a,second=b,metric=k,**met.paired([index[s,a][k]-index[s,b][k]for s in ids])))
    for k,v in [('seeds',raw),('summary',avg),('physical',cost),('pairs',paired)]:scoring.out('allocation_'+k,v)
    for z in avg:print(z['method'],*[round(z[key],3)for key in ('set','fixed','gain','held_gain','distinct','train_tokens')])
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='report':report()
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    else:
        os.nice(12)
        ids=list(map(int,sys.argv[1:]))
        assert ids and len(set(ids))==len(ids)
        def worker(s):
            params(s)
            with (root(s)/'run.log').open('a',buffering=1)as f:
                z=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=f,stderr=subprocess.STDOUT)
            print(s,z.returncode,flush=True);return z.returncode
        with ThreadPoolExecutor(3)as pool:errors=list(pool.map(worker,ids))
        raise SystemExit(int(any(errors)))

