"""H2/H4 training by H2/H4 deployment, with an equal-code-call training control."""
import sys,os,random,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import trial as t,proposal as prop
from trial import c,env,st,read,write,lock,HERE,home,CONF,ROLE
ROOT=HERE/'depth'
RAW=c.inner.call
CODE='Write a deterministic compact Python heuristic.'
F=c.inner.F
# keys = name, training depth, opportunities, deployment depth
DESIGN=(('2-36-2',2,36,2),('4-36-2',4,36,2),('4-18-2',4,18,2),('2-36-4',2,36,4),('4-36-4',4,36,4))
def root(s):
    assert s in CONF
    return ROOT/str(s)
def guard():
    if (ROOT/'STOP').exists():raise RuntimeError('Paused depth experiment')
    t.guard()
def inputs():
    here=Path(__file__)
    return dict(base=env.digest(t.verify()),code=c.sha(here),protocol=c.sha(HERE/'depth.md'),
                evaluator=c.sha(Path(c.inner.__file__)),analysis=c.sha(HERE/'depth_results.py'),
                design=[list(z)for z in DESIGN],seeds=list(CONF),schedule='sequential')
def signed(s):
    assert read(ROOT/'manifest.json')==inputs()
    assert (home(s)/'end.json').is_file()
    return dict(seed=s,chosen=t.plan(s)[-1],cohort=env.digest(read(home(s)/'end.json')),main=env.digest(inputs()))
def req(seed,system,body,temp,limit):
    return dict(model=env.MODEL,messages=[dict(role='system',content=system),dict(role='user',content=body)],
        seed=seed,user='fair-study-'+str(seed),temperature=temp,max_tokens=limit)
def fetch(tag,prompt,seed,system=CODE,temp=.7,limit=2200,phase='inner',kind='heuristic'):
    guard()
    s=int(tag.split('/')[2]);assert s==t.active
    earlier=home(s)/'requests'/(tag+'.json')
    fresh=root(s)/'requests'/(tag+'.json')
    if earlier.exists():
        saved=read(earlier)
        if saved['request']==req(seed,system,prompt,temp,limit):
            assert not fresh.exists()
            return (saved['completion']['choices'][0]['message'].get('content') or '').strip()
    return RAW(tag,prompt,seed,system,temp,limit,phase,kind)
def win(drafts):
    return max(drafts,key=c.inner.key)
def program(drafts):
    v=win(drafts)
    return v['source']if any(x>-100 for x in v['design'])else ''
def select(text,tag,trials,k):
    winners={f:win(trials[f][:k])for f in F}
    src={f:program(trials[f][:k])for f in F}
    des={f:winners[f]['design']for f in F}
    sel={f:env.scored(src[f],'selection',f)['scores']for f in F}
    r=dict(skill=text,tag=tag,mode='sequential',sources=src,
      trials={f:trials[f][:k]for f in F},selected={f:v['iteration']for f,v in winners.items()})
    for split,values in [('design',des),('selection',sel)]:
        r[split]=[values[f][i]for i in range(env.COUNTS[split])for f in F]
    return r
def bundle(s,tag,maxk):return root(s)/('h'+str(maxk))/(tag+'.json')
def implementation(s,role,j,text,maxk=4):
    assert s==t.active and maxk in (2,4)
    guard()
    tag=f'impl/{role}/{s}/{j:03d}/'+env.digest(text)[:24]
    with c._lock_file(root(s)/'cache-locks'/env.digest(tag)):
        end=bundle(s,tag,maxk)
        if end.exists():
            z=read(end)
            assert z['skill']==text and z['tag']==tag
            return z
        prior=t.record(s,tag)
        baseline=read(prior) if prior.is_file()else None
        if baseline:
            assert baseline['tag']==tag and baseline['skill']==text
            # Check both exact compiler prompts before reusing the stored prefix.
            for f in F:
                for i in [1,2]:
                    body=c.inner.prompt(text,f,baseline['trials'][f][0]if i==2 else None)
                    exp=req(c.x.evalseed(s,role,j,f,i),CODE,body,.7,2200)
                    raw=read(home(s)/'requests'/tag/'inner'/f/(str(i)+'.json'))
                    assert raw['request']==exp
        def family(f):
            d=list(baseline['trials'][f])if baseline else []
            for i in range(len(d)+1,maxk+1):
                task=tag+'/inner/'+f+'/'+str(i)
                item=c.inner.one(text,f,task,c.x.evalseed(s,role,j,f,i),d[-1]if d else None)
                item['iteration']=i
                d.append(item)
            return f,d
        with ThreadPoolExecutor(3)as threads:trials=dict(threads.map(family,F))
        # H2 is needed only when comparing test depth, not for training choices.
        if role==ROLE:
            shorter=select(text,tag,trials,2)
            if baseline:assert shorter==baseline
            lock(bundle(s,tag,2),shorter)
            if maxk==2:return shorter
        longer=select(text,tag,trials,4)
        lock(end,longer)
        return longer
def exports(s):
    chosen=t.plan(s)[-1]
    new=read(root(s)/'fit'/'state.json')
    assert len(new['members'])==18 and len(new['rounds'])==6
    docs={}
    for name,dep,num,k in DESIGN:
        docs[name]=read(home(s)/'frozen.json')['docs'][chosen] if dep==2 else new['rounds'][num//6-1]['texts']
        assert len(docs[name])==3
    return docs
def program_plan(s,docs):
    refs,jobs=t.draw_keys(s,docs)
    limits={}
    for name,dep,num,k in DESIGN:
        assert len(set(v for block in refs[name]for v in block))==9
        for block in refs[name]:
            for tag in block:limits[tag]=max(k,limits.get(tag,0))
    assert set(limits)==set(jobs)
    assert refs['2-36-2']==refs['2-36-4'] and refs['4-36-2']==refs['4-36-4']
    return refs,jobs,limits
def scored(s,tag,k):
    return root(s)/'scored'/f'{k}-{env.digest(tag)}.json'
def run(s):
    h=root(s);h.mkdir(exist_ok=True,parents=True)
    with c._lock_file(h/'run.lock'):
        sig=signed(s)
        lock(h/'design.json',sig)
        if (h/'done.json').exists():return
        t.active=s
        c.inner.D=c.x.D=h
        env.evaluation.TASKS=t.interface(True)
        c.inner.health=c.x.health=guard
        c.x.implementation=implementation
        guard()
        env._GW=t.Ledger(h)
        with patch.object(c.inner,'call',fetch):
            chosen=sig['chosen']
            agent=prop.Env(s,chosen)
            result=prop.run(agent,s,c.S0,h/'fit',36)
            docs=exports(s)
            assert docs['4-36-2']==result
            lock(h/'frozen.json',docs)
            refs,jobs,limits=program_plan(s,docs)
            todo=list(jobs);random.Random(5613+s).shuffle(todo)
            def execute(tag):
                j,text=jobs[tag]
                assert implementation(s,ROLE,j,text,limits[tag])['tag']==tag
            print('readout',s,len(jobs),flush=True)
            with ThreadPoolExecutor(2)as tr:list(tr.map(execute,todo))
        panel=t.panel(s)
        for tag in todo:
            for k in range(2,limits[tag]+1,2):
                guard()
                r=read(bundle(s,tag,k))
                old=home(s)/'scored'/(tag.replace('/','_')+'.json')
                if k==2 and old.exists():
                    v=read(old);assert v['implementation']==env.digest(r)and v['panel']==env.digest(panel)
                    z,err=v['scores'],v['errors']
                elif k==4 and read(bundle(s,tag,2))['sources']==r['sources']:
                    v=read(scored(s,tag,2));assert v['tag']==tag
                    z,err=v['scores'],v['errors']
                else:
                    z,err=c.assess.score_draw(r['sources'],panel,env,output=HERE/'evaluation')
                assert len(z)==120 and z.count(-100)==len(err)
                lock(scored(s,tag,k),dict(tag=tag,k=k,stamp=env.digest(r),scores=z,errors=err))
        lock(h/'done.json',dict(seed=s,refs=refs,limits=limits,panel=env.digest(panel)))
        print('done',s,flush=True)
def test():
    import tempfile
    # Verify that choosing from the archived 2-draft prefix exactly reproduces the project.
    s=t.DEV[0]
    state=t.state(s,'set')
    cache={}
    for i in (0,1,12,16):
        for tag in state['members'][i]['cache_tags']:
            old=read(c.cached(s,tag))
            for ix,f in enumerate(F):
                key=(old['sources'][f],'selection',f)
                cache[key]=dict(scores=old['selection'][ix::3])
            with patch.object(env,'scored',lambda *v:cache[v]):
                two=select(old['skill'],tag,old['trials'],2)
                assert two==old
                extended={f:d+[dict(d[0],iteration=3),dict(d[1],iteration=4)]for f,d in old['trials'].items()}
                four=select(old['skill'],tag,extended,4)
                assert (two['sources'],two['selected'])==(four['sources'],four['selected'])
    docs={n:[str(d),str(u),'same']for n,d,u,k in DESIGN}
    refs,jobs,limits=program_plan(CONF[0],docs)
    assert len(jobs)==15 and list(limits.values()).count(2)==3
    # A later successful draft can still be worse on design.
    z=[dict(iteration=i,design=y)for i,y in enumerate(([1,1],[1,3],[5,9],[4,5]),1)]
    assert win(z[:2])['iteration']==2 and win(z)['iteration']==3
    print('Verified 8 exact archived H2 prefixes, H4 tie preservation and cross-arm readout reuse.')
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='check':test()
    elif sys.argv[1]=='seal':
        test()
        ROOT.mkdir(exist_ok=True)
        lock(ROOT/'manifest.json',inputs())
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    else:
        ids=list(map(int,sys.argv[1:]))
        assert ids and len(ids)==len(set(ids))and all(s in CONF and (home(s)/'end.json').is_file() for s in ids)
        os.nice(12)
        def work(s):
            h=root(s);h.mkdir(exist_ok=True,parents=True)
            with (h/'run.log').open('a',buffering=1)as stream:
                p=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=stream,stderr=subprocess.STDOUT)
            print(s,p.returncode,flush=True);return p.returncode
        with ThreadPoolExecutor(3)as pool:v=list(pool.map(work,ids))
        raise SystemExit(int(any(v)))
