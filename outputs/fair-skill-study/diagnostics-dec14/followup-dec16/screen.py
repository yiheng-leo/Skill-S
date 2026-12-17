"""Spend the same six evaluations per update on four tries and two rechecks.
Invoked independently, using only completed confirmation training jobs.
"""
import os,sys,subprocess,csv,random,itertools
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):os.environ[key]='1'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from statistics import fmean
import trial as t,proposal as prop,context_check as ctx,scoring,probe_summary as ps,blind
from trial import c,env,st,CONF,home,read,lock,HERE,metrics_abc as met
import numpy as np
FOLDER=HERE/'screen'
def configure():
    ctx.FOLDER=FOLDER
    env.evaluation.TASKS=t.interface(True)
def mask():
    assert read(HERE/'choice.json')['method']=='transfer'
    return dict(inputs=env.digest(t.verify()),choice=c.sha(HERE/'choice.json'),
                files={p:c.sha(HERE/p)for p in ('screen.md','screen.py','context_check.py','proposal.py')})
def signature(s):
    assert s in CONF and read(FOLDER/'manifest.json')==mask()
    assert (home(s)/'end.json').exists()
    return dict(seed=s,base=env.digest(read(home(s)/'end.json')),code=env.digest(mask()))
def weighted(a):
    return float((a[...,:84].mean()+a[...,84:].mean())/2.)
def screen(old,first):
    assert len(old)==3 and len(first)==4
    incumbent=np.asarray([m['observations']for m in old]).mean(1).max(0)
    x=np.array([m['design']+m['selection']for m in first])
    assert x.shape==(4,120)and np.isfinite(x).all()and incumbent.shape==(120,)
    def rank(block):
        y=x[list(block)]
        return (-int((y[:,:84]==-100).any(1).sum()),round(weighted(np.maximum(y.max(0),incumbent)),10),
                round(weighted(y),10),tuple(-v for v in block))
    return max(itertools.combinations(range(4),2),key=rank)
def make_member(i,op,parents,doc,rs,prior):
    tags=[r['tag']for r in rs]
    assert len(set(tags))==2
    member=st.alg.member(env,rs,tags,f's{i+1:02d}',doc,op,parents)
    member.update(slot=i,observations=[r['design']+r['selection']for r in rs],cache_tags=tags,
        proposal_tag=f'new-{i}',duplicate_of=next((m['id']for m in prior if m['skill']==doc),None))
    member['examples']={k:[(v or '')[:1600] for v in a]for k,a in member['examples'].items()}
    return member
def config(s,live):
    configure()
    if live:
        ctx.guard()
        c.inner.D=c.x.D=ctx.root(s)
        c.inner.health=c.x.health=ctx.guard
        t.active=s
        env._GW=t.Ledger(ctx.root(s))
class Worker:
    def __init__(self,s,live=False):
        self.s=s;self.live=live
        self.path=ctx.root(s);self.main=home(s)
        self.used={};self.ordinals=set();self.nprop=0
        self.h=prop.Env(s,'transfer')
    def charge(self,root,key):
        assert root in (self.path,self.main)and key not in self.used
        self.used[key]=root
    def propose(self,g,j,old,members):
        s=self.s;h=self.h
        extra=j==3
        idx=(s-CONF[0]+g-1)%3 if extra else j
        i=3*g+idx
        assert 1<=i<18 and idx in range(3)
        assert len(members)<=max(1,3*g)
        orig=c.inner.call
        def writer(tag,body,num,system,temp,lim,**kw):
            assert tag==h.key+f'/set/{s}/{i:02d}/propose'
            if extra:num=int(env.digest(['screen-extra',s,g,idx])[:7],16)
            expected=dict(messages=[dict(role='system',content=system),dict(role='user',content=body)],
                       model=env.MODEL,temperature=temp,seed=num,max_tokens=lim,user='fair-study-'+str(num))
            original='requests/'+tag+'.json'
            newkey=f'ops/screen/{s}/{g}/{j}/propose'
            rel='requests/'+newkey+'.json'
            if not extra and read(self.main/original)['request']==expected:
                assert not (self.path/rel).exists()
                folder=self.main;rel=original
            else:
                folder=self.path
                if self.live:
                    ctx.guard()
                    orig(newkey,body,num,system,temp,lim,**kw)
            r=read(folder/rel)
            assert r['request']==expected
            self.charge(folder,rel);self.nprop+=1
            if g==0 or (g==1 and not extra):assert folder==self.main
            return (r['completion']['choices'][0]['message'].get('content')or'').strip()
        with patch.object(c.inner,'call',writer):
            return prop.candidate(h,f'set/{s}/{i:02d}',s,c.S0,i,old,members)
    def code(self,j,doc,role='train'):
        assert (role,j)not in self.ordinals
        self.ordinals.add((role,j))
        tag=f'impl/{role}/{self.s}/{j:03d}/'+env.digest(doc)[:24]
        if self.live:
            ctx.guard()
            assert ctx.implementation(self.s,role,j,doc)['tag']==tag
        p=ctx.lookup(self.s,tag);r=read(p);folder=p.parents[4]
        assert r['skill']==doc and r['tag']==tag and r['mode']=='sequential'
        if role=='train'and (j<=5 or j in (6,8,10)):assert folder==self.main
        for k,f in enumerate(met.F):
            trials=r['trials'][f]
            assert len(trials)==2
            for n,v in enumerate(trials,1):
                key=f'requests/{tag}/inner/{f}/{n}.json'
                q=read(folder/key)
                num=c.x.evalseed(self.s,role,j,f,n)
                text=c.inner.prompt(doc,f,None if n==1 else trials[0])
                req=q['request']
                assert req['messages']==[dict(role='system',content='Write a deterministic compact Python heuristic.'),dict(role='user',content=text)]
                assert req['seed']==num and req['model']==env.MODEL and req['user']=='fair-study-'+str(num)
                assert req['temperature']==.7 and req['max_tokens']==2200
                assert env.strip_fence((q['completion']['choices'][0]['message'].get('content')or'').strip())==v['source']
                self.charge(folder,key)
            win=max(trials,key=c.inner.key)
            assert r['selected'][f]==win['iteration']and r['design'][k::3]==win['design']
        return r
    def step(self,g,old,archive):
        # Prepare the entire group before observing a sibling score.
        choices=[self.propose(g,j,old,archive)for j in range(4)]
        assert choices[-1][:2]==choices[(self.s-CONF[0]+g-1)%3][:2]
        first=[self.code(6*g+d,doc) for d,(_,_,doc)in zip((0,2,4,1),choices)]
        pair=screen(old,first)
        new=[]
        for j,d in zip(pair,(3,5)):
            op,parents,doc=choices[j]
            second=self.code(6*g+d,doc)
            new.append(make_member(3+(g-1)*4+j,op,parents,doc,[first[j],second],archive+new))
        snap=st._snapshot(g,old,new)
        archive+=new
        live=[next(v for v in archive if v['id']==a)for a in snap['ids']]
        step=dict(seed=self.s,generation=g,first_ids=[v['tag']for v in first],
            operators=[v[0]for v in choices],parent_ids=[v[1]for v in choices],checked=list(pair),
            second_ids=[v['cache_tags'][1]for v in new],live=snap['ids'],merit=snap['merit'],
            changed=sum(v['id']in snap['ids'] for v in new),selection=snap['selection'])
        return live,step
    def train(self,limit=5):
        # Only the initialization is imported. Rebuild its proposal and code calls.
        initial=t.state(self.s,'transfer')
        g0=initial['members'][:3]
        assert len(g0)==3 and g0[0]['skill']==c.S0
        for i,m in enumerate(g0):
            if i:
                op,parents,doc=self.propose(0,i,[],g0[:1])
                assert (op,parents,doc)==(m['operator'],m['parents'],m['skill'])
            for j in (0,1):
                r=self.code(i*2+j,m['skill'])
                assert r['tag']==m['cache_tags'][j]and r['design']+r['selection']==m['observations'][j]
        assert st._snapshot(0,[],g0)==initial['rounds'][0]
        archive=list(g0)
        old=[next(v for v in g0 if v['id']==z)for z in initial['rounds'][0]['ids']]
        rounds=[]
        for g in range(1,limit+1):
            old,r=self.step(g,old,archive)
            rounds.append(r)
            if self.live:
                lock(self.path/f'g{g}.json',r)
                print(self.s,'round',g,'done',flush=True)
        assert len(archive)==3+2*limit and self.nprop==2+4*limit
        assert self.ordinals=={('train',j)for j in range(6*(limit+1))}
        assert len(self.used)==self.nprop+36*(limit+1)
        return old,rounds
def prepare(s,old):
    docs={'screen':[m['skill']for m in old]}
    raw=np.array([v['observations']for v in old])[:,:,84:]
    assert raw.shape==(3,2,36)
    def from_training(seed,method,texts,main):
        assert seed==s and method=='screen' and texts==docs['screen']
        return raw
    frozen=dict(seed=s,docs=docs,panel=env.digest(t.panel(s)))
    with patch.object(blind,'archive_scores',from_training):
        policy=blind.learn(t,s,frozen)
    return frozen,policy
def run(s):
    configure()
    b=ctx.root(s)
    for path in (b,b/'scored'):path.mkdir(parents=True,exist_ok=True)
    with c._lock_file(b/'run.lock'):
        lock(b/'design.json',signature(s))
        if (b/'done.json').exists():return
        config(s,True);work=Worker(s,True)
        old,_=work.train()
        frozen,policy=prepare(s,old)
        lock(b/'frozen.json',frozen);lock(b/'policy.json',policy)
        refs,jobs=t.draw_keys(s,frozen['docs'])
        keys=list(jobs);random.Random(179419+s).shuffle(keys)
        for tag in keys:
            j,doc=jobs[tag]
            rec=work.code(j,doc,t.ROLE)
            assert tag==rec['tag']
            dest=b/'scored'/(env.digest(tag)+'.json')
            if dest.exists():continue
            ctx.guard()
            shared=home(s)/'scored'/(tag.replace('/','_')+'.json')
            if shared.exists():
                original=read(shared)
                assert original['implementation']==env.digest(rec)and original['panel']==frozen['panel']
                scores,err=original['scores'],original['errors']
            else:
                scores,err=c.assess.score_draw(rec['sources'],t.panel(s),env,output=FOLDER/'evaluation')
            assert len(scores)==120 and scores.count(-100)==len(err)
            lock(dest,dict(tag=tag,stamp=env.digest(rec),scores=scores,errors=err))
        lock(b/'done.json',dict(seed=s,refs=refs))
def audit(s):
    configure();b=ctx.root(s)
    assert read(b/'design.json')==signature(s)
    w=Worker(s)
    kept,steps=w.train()
    for r in steps:assert read(b/f"g{r['generation']}.json")==r
    paid=ps.ledger(b);shared=ps.ledger(home(s))
    def cost(keys):
        return ps.tokens(keys,{k:(paid if w.used[k]==b else shared)[k]for k in keys})
    training=set(w.used)
    assert len(training)==238
    tr=cost(training)
    frozen,policy=prepare(s,kept)
    assert frozen==read(b/'frozen.json')and policy==read(b/'policy.json')
    refs,jobs=t.draw_keys(s,frozen['docs'])
    records={}
    for tag,(j,doc)in jobs.items():
        rec=w.code(j,doc,t.ROLE)
        z=read(b/'scored'/(env.digest(tag)+'.json'))
        assert z['tag']==tag and z['stamp']==env.digest(rec)
        records[tag]=dict(scores=z['scores'],selection=rec['selection'])
    assert read(b/'done.json')==dict(seed=s,refs=refs)
    assert {k for k in w.used if w.used[k]==b}==set(paid)
    assert len(paid)<=233
    testkeys=set(w.used)-training;assert len(testkeys)==54
    te=cost(testkeys)
    own=ps.tokens(paid,paid)
    grid=refs['screen']
    x,v=[np.array([[records[tag][field]for tag in g]for g in grid])for field in ('scores','selection')]
    stats,fams=met.evaluate(x,v)
    detail=[dict(seed=s,generation=r['generation'],extra=r['operators'][-1],
               extra_checked=int(3 in r['checked']),changed=r['changed'],selection=r['selection'],
               merit=r['merit'],checked=' '.join(str(n+1)for n in r['checked']),live=' '.join(r['live'])) for r in steps]
    row=dict(seed=s,method='screen',**stats,**{f+'_set':v[0]['set'] for f,v in zip(met.F,fams)},
             **blind.evaluate(policy['weights']['screen'],x),train_calls=tr['calls'],test_calls=te['calls'],
             train_tokens=tr['total_tokens'],test_tokens=te['total_tokens'],tokens=tr['total_tokens']+te['total_tokens'])
    programs=[dict(seed=s,slot=i+1,draw=j+1,problem=f,
              **{f'val_{q+1:02d}':float(z)for q,z in enumerate(v[i,j,k::3])},
              **{f'test_{q+1:02d}':float(z)for q,z in enumerate(x[i,j,k*40:(k+1)*40])})
              for i,j,k in itertools.product(range(3),repeat=3)for f in [met.F[k]]]
    return row,dict(seed=s,**own),detail,programs
def report():
    a=[];p=[];steps=[];pairs=[];programs=[]
    for s in CONF:
        row,v,d,q=audit(s);a.append(row);p.append(v);steps+=d;programs+=q
    core=list(csv.DictReader((HERE/'tables/confirm_seeds.csv').open()))
    for name in ('transfer','informed'):
        base={int(d['seed']):d for d in core if d['method']==name}
        for k in (*scoring.METRICS,'tsp_set','cvrp_set','bp_set','one_family','one_near','all_family','all_near','train_tokens','tokens'):
            if k in a[0]:
                pairs.append(dict(first='screen',second=name,metric=k,**met.paired([r[k]-float(base[r['seed']][k])for r in a])))
    summary=list(scoring.subsets(a,('method',)))
    assert len(programs)==162 and len(steps)==30
    for k,v in [('seeds',a),('summary',summary),('physical',p),('pairs',pairs),('rounds',steps),('programs',programs)]:
        scoring.out('screen_'+k,v)
    print('Verified six pairs',*(f"{k} {summary[0][k]:.3f}"for k in ('set','gain','held_set','held_gain','one_near')))
def dry():
    # Reconstruct the actual shared prefix using saved data. Do not enter the gateway.
    configure()
    ids=[s for s in CONF if (home(s)/'transfer'/'g1.json').exists()]
    assert ids
    for s in ids:
        w=Worker(s)
        old,_=w.train(0)
        arc=t.state(s,'transfer')['members']
        for j in range(3):
            target=arc[j+3]
            op,parents,doc=w.propose(1,j,old,arc[:3])
            assert (op,parents,doc)==(target['operator'],target['parents'],target['skill'])
            rs=[w.code(6+2*j+k,doc) for k in (0,1)]
            candidate=make_member(j+3,op,parents,doc,rs,arc[:j+3])
            for k in ('id','skill','individual','observations','examples','cache_tags'):assert candidate[k]==target[k]
        assert len(w.used)==77
        x=prepare(s,old)
        assert len(x[1]['weights']['screen'])==4
    print('Verified real shared initial generation and its three first child programs offline',ids)
if __name__=='__main__':
    os.umask(0o077);configure()
    if sys.argv[1]=='seal':
        dry();FOLDER.mkdir(exist_ok=True);lock(FOLDER/'manifest.json',mask())
        print('Sealed',env.digest(mask()))
    elif sys.argv[1]=='check':dry()
    elif sys.argv[1]=='report':report()
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    else:
        os.nice(14)
        ids=list(map(int,sys.argv[1:]))
        assert ids and len(ids)==len(set(ids))and all(s in CONF for s in ids)
        def worker(s):
            folder=ctx.root(s);folder.mkdir(exist_ok=True,parents=True)
            with (folder/'run.log').open('a',buffering=1)as f:
                p=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=f,stderr=subprocess.STDOUT)
            print(s,p.returncode,flush=True);return p.returncode
        with ThreadPoolExecutor(3)as group:events=list(group.map(worker,ids))
        raise SystemExit(int(any(events)))
