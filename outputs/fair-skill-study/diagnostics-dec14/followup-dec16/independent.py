"""No-feedback proposal and direct-hint controls for the new method. Same costs, same seeds."""
import os,sys,time,subprocess,random,csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import trial as t,context_check as ctx,proposal as prop,scoring,probe_summary as ps
from trial import c,env,st,CONF,home,read,write,lock,HERE,metrics_abc as met
import numpy as np
# No changes are made to the baseline experiment. This entry runs as a separate process.
FOLDER=HERE/'independent'
ctx.FOLDER=FOLDER
def author(s,use):
    h=c.x.Env('set',s,'simple',36,3,0)
    h.seed_key=h.key
    h.key=f'ops/independent/{s}/0'
    h.run_key+='-independent-'+str(use)
    h.use=use
    return h
def message(use):
    lines=['Independently design one operational variant of the starting guidance. Choose a concrete, reusable decision rule. Reason about when it may help, and state its trigger, bounded computation, fallback and tie breaking. Use only observable inputs. Aim to improve the stated objective.',
        'Each new agent sees one of these interfaces:\n'+'\n'.join(t.interface(True).values()),
        env.evaluation.CONTRACT,'Starting text:\n'+c.S0]
    if use:lines.append('Optional strategy:\n'+prop.PRIOR)
    return '\n\n'.join(lines+['Return only the complete, updated, standalone skill.'])
def candidate(h,tag,seed,starter,i,previous,members):
    assert starter==c.S0 and tag==f'set/{seed}/{i:02d}'
    if not i:return 'initial',[],starter
    path=tag+'/propose'
    num=int(env.digest(h.seed_key+'/'+path)[:7],16)
    raw=c.inner.call(h.key+'/'+path,message(h.use),num,prop.SYSTEM,.45,1680,phase='operator-set',kind='operator')
    return 'independent',['s01'],prop.standalone(raw,c.S0)
training=st._bind(st.run,_candidate=candidate)
def direct(use):return c.S0+('\n\nOptional strategy:\n'+prop.PRIOR if use else '')
def mask():
    return dict(protocol=env.digest(t.verify()),study=c.sha(HERE/'independent.md'),
         source=c.sha(HERE/'independent.py'),common=c.sha(HERE/'context_check.py'),
         messages=[env.digest((message(z),direct(z)))for z in (False,True)])
def sign(s):
    assert s in CONF and read(FOLDER/'manifest.json')==mask()
    assert (home(s)/'end.json').exists()
    arm=t.plan(s)[-1]
    return dict(seed=s,base=arm,hint=arm in ('prior','transfer'),parent=env.digest(read(home(s)/'end.json')),manifest=env.digest(mask()))
def run(s):
    folder=ctx.root(s);folder.mkdir(parents=True,exist_ok=True)
    with c._lock_file(folder/'run.lock'):
        sig=sign(s);lock(folder/'design.json',sig)
        if (folder/'done.json').exists():return
        c.inner.D=c.x.D=folder
        c.inner.health=c.x.health=ctx.guard
        c.x.implementation=ctx.implementation
        t.active=s
        env.evaluation.TASKS=t.interface(True)
        ctx.guard()
        env._GW=t.Ledger(folder)
        h=author(s,sig['hint'])
        trials=training(h,s,c.S0,folder/'created',36)
        docs={'independent':trials,'direct':[direct(h.use)]*3}
        lock(folder/'frozen.json',docs)
        refs,jobs=t.draw_keys(s,docs)
        todo=list(jobs);random.Random(5613+s).shuffle(todo)
        def worker(tag):
            j,text=jobs[tag]
            assert ctx.implementation(s,t.ROLE,j,text)['tag']==tag
        with ThreadPoolExecutor(2) as pool:list(pool.map(worker,todo))
        hold=t.panel(s)
        for tag in todo:
            ctx.guard()
            imp=read(ctx.lookup(s,tag))
            dest=folder/'scored'/(env.digest(tag)+'.json')
            z,err=c.assess.score_draw(imp['sources'],hold,env,output=FOLDER/'evaluation')
            assert len(z)==120 and sum(r==-100 for r in z)==len(err)
            lock(dest,dict(tag=tag,stamp=env.digest(imp),selection=imp['selection'],scores=z,errors=err))
        lock(folder/'done.json',dict(seed=s,refs=refs))
        print('done',s,flush=True)
def audit(s):
    b=ctx.root(s)
    sig=sign(s);assert read(b/'design.json')==sig
    docs=read(b/'frozen.json')
    assert docs['direct']==[direct(sig['hint'])]*3
    h=author(s,sig['hint'])
    hist=read(b/'created/state.json')
    m=hist['members'];assert len(m)==18 and m[0]['skill']==c.S0
    prev=[]
    for g in range(6):
        step=st._snapshot(g,prev,m[3*g:3*g+3])
        assert step==hist['rounds'][g]
        prev=[next(obj for obj in m if obj['id']==code)for code in step['ids']]
    assert docs['independent']==step['texts']
    ledger=ps.ledger(b);other=ps.ledger(home(s));own=set();charges={};training_tags=[]
    def verify(tag,j,doc,role):
        src=ctx.lookup(s,tag);root=src.parents[4]
        rr=read(src)
        assert rr['skill']==doc and rr['tag']==tag==f'impl/{role}/{s}/{j:03d}/'+env.digest(doc)[:24]
        for f in met.F:
            for n in (1,2):
                key=f'requests/{tag}/inner/{f}/{n}.json'
                prompt=read(root/key)['request']
                assert prompt['seed']==c.x.evalseed(s,role,j,f,n)and prompt['model']==env.MODEL
                assert prompt['messages'][-1]['content']==c.inner.prompt(doc,f,rr['trials'][f][0]if n==2 else None)
                if root==b:
                    own.add(key);charges[key]=ledger[key]
                else:charges[key]=other[key]
        return rr
    env.evaluation.TASKS=t.interface(True)
    for i,item in enumerate(m):
        for k,tag in enumerate(item['cache_tags']):
            rr=verify(tag,2*i+k,item['skill'],'train')
            assert rr['design']+rr['selection']==item['observations'][k]
            training_tags.append(tag)
        if i:
            key=f"requests/{h.key}/set/{s}/{i:02d}/propose.json"
            req=read(b/key)
            raw=req['request']
            assert raw['messages']==[dict(role='system',content=prop.SYSTEM),dict(role='user',content=message(h.use))]
            num=int(env.digest(h.seed_key+f'/set/{s}/{i:02d}/propose')[:7],16)
            assert raw['seed']==num and raw['temperature']==.45 and raw['max_tokens']==1680 and raw['model']==env.MODEL
            assert prop.standalone(req['completion']['choices'][0]['message']['content']or'',c.S0)==item['skill']
            assert item['operator']=='independent'and item['parents']==['s01']
            own.add(key);charges[key]=ledger[key]
    assert len(set(training_tags))==36 and len(charges)==233
    train=ps.tokens(charges,charges)
    refs,jobs=t.draw_keys(s,docs)
    assert read(b/'done.json')==dict(seed=s,refs=refs)
    saved={}
    for tag,(j,doc)in jobs.items():
        rr=verify(tag,j,doc,t.ROLE)
        z=read(b/'scored'/(env.digest(tag)+'.json'))
        assert z['stamp']==env.digest(rr)and z['tag']==tag and z['selection']==rr['selection']
        saved[tag]=z
    assert own==set(ledger)
    rows=[]
    for name,grid in refs.items():
        x,w=[np.asarray([[saved[tag][a]for tag in g]for g in grid])for a in ('scores','selection')]
        stats,fams=met.evaluate(x,w)
        keys=[f'requests/{tag}/inner/{f}/{n}.json'for g in grid for tag in g for f in met.F for n in (1,2)]
        assert len(set(keys))==54
        cost=ps.tokens(keys,charges)
        row=dict(seed=s,method=name,**stats,**{f+'_set':v[0]['set']for (f,v)in zip(met.F,fams)},
            train_calls=train['calls'] if name=='independent'else 0,train_tokens=train['total_tokens']if name=='independent'else 0,
            test_calls=54,test_tokens=cost['total_tokens'],unique=len(set(docs[name])))
        rows.append(row)
    return rows,dict(seed=s,**ps.tokens(own,ledger))
def report():
    complete=[s for s in CONF if (ctx.root(s)/'done.json').is_file()]
    assert complete==list(CONF)
    rows=[];physical=[]
    for s in complete:
        vals,charges=audit(s);rows.extend(vals);physical.append(charges)
    suite=list(scoring.subsets(rows,('method',)))
    core=list(csv.DictReader((HERE/'tables/confirm_seeds.csv').open()))
    pairs=[]
    for candidate_name in (t.plan(CONF[0])[-1],'informed'):
        base={int(v['seed']):v for v in core if v['method']==candidate_name}
        for target in ('independent','direct'):
            for k in (*met.KEYS,'tsp_set','cvrp_set','bp_set'):
                delta=[float(base[r['seed']][k])-r[k]for r in rows if r['method']==target]
                assert len(delta)==6
                pairs.append(dict(first=candidate_name,second=target,metric=k,**met.paired(delta)))
    for label,data in [('summary',suite),('physical',physical),('seeds',rows),('pairs',pairs)]:
        scoring.out('independent_'+label,data)
    print('verified',len(rows),'seed-level comparisons',sum(v['calls']for v in physical),'new metered calls')
def check():
    import tempfile
    from unittest.mock import patch
    for use in (False,True):
        h=author(CONF[0],use)
        assert direct(use).startswith(c.S0)and (prop.PRIOR in message(use))==use
        assert message(use).count(c.S0)==1
        seq=[]
        def testcall(path,text,seed,system,temp,limit,**kwargs):
            assert system==prop.SYSTEM and text==message(use) and temp==.45 and limit==1680
            seq.append((text,seed));return 'Updated standalone skill'
        test=st._bind(candidate,c=type('H',(),{'inner':type('G',(),{'call':staticmethod(testcall)}),'S0':c.S0}))
        for i in range(18):
            val=test(h,f'set/{h.s}/{i:02d}',h.s,c.S0,i,None,None)
            if i:assert val==('independent',['s01'],'Updated standalone skill')
            else:assert val==('initial',[],c.S0)
        assert len(seq)==17 and len(set(v[0]for v in seq))==1 and len(set(v[1]for v in seq))==17
    s=c.SEEDS[0]
    hist=t.candidates.data(s,'random')
    def evaluate(tag,skill,mode='sequential'):
        i=c.x.ordinal(tag,'set',0,3)
        record=hist['members'][i//2]['cache_tags'][i%2]
        accepted=read(c.cached(s,record))
        assert accepted['skill']==skill
        return dict(accepted,tag=tag,cache_tag=record)
    def saved(path,*args,**kwargs):
        return hist['members'][int(path.split('/')[-2])]['skill']
    with tempfile.TemporaryDirectory(prefix='test-independent-')as dst,patch.object(c.inner,'call',saved):
        h=author(s,True)
        h.evaluate=evaluate
        assert training(h,s,c.S0,dst,36)==hist['rounds'][5]['texts']
        assert training(h,s,c.S0,dst,36)==hist['rounds'][5]['texts']
    print('Verified the full independent control and resume on archived responses.')
    print('verified one fixed prompt with 17 independent request seeds in both configurations')
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='worker':run(int(sys.argv[2]))
    elif sys.argv[1]=='report':report()
    elif sys.argv[1]=='check':check()
    elif sys.argv[1]=='seal':
        check()
        FOLDER.mkdir(exist_ok=True)
        lock(FOLDER/'manifest.json',mask())
    else:
        ids=list(map(int,sys.argv[1:]))
        assert ids and len(ids)==len(set(ids))and all(s in CONF and (home(s)/'end.json').exists()for s in ids)
        os.nice(12)
        def work(s):
            folder=ctx.root(s);folder.mkdir(exist_ok=True,parents=True)
            with (folder/'run.log').open('a',buffering=1)as stream:
                p=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=stream,stderr=subprocess.STDOUT)
            print(s,p.returncode,flush=True);return p.returncode
        with ThreadPoolExecutor(3)as pool:v=list(pool.map(work,ids))
        raise SystemExit(int(any(v)))
