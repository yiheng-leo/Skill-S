"""Secondary ablation of optimizer context in the new matched cohorts.
This uses the pinned SkillOpt optimizer in its own namespace. It is optional.
Existing training and evaluation outputs are read-only, including the informed branch.
"""
import os,sys,subprocess,random,json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import trial as t,scoring,probe_summary
from trial import c,env,read,lock,write,HERE,home,CONF,metrics_abc as met
import numpy as np
FOLDER=HERE/'context'
def root(s):
    assert s in CONF
    return FOLDER/str(s)
def guard():
    if (FOLDER/'STOP').exists():raise RuntimeError('Paused context check')
    t.guard()
def lookup(s,tag):
    a=t.record(s,tag);b=root(s)/(tag+'.json')
    if a.exists():
        assert not b.exists()
        return a
    return b
def implementation(s,role,j,text):
    guard()
    tag=f'impl/{role}/{s}/{j:03d}/'+env.digest(text)[:24]
    path=lookup(s,tag)
    if not path.exists():return c.BASEIMPL(s,role,j,text)
    r=read(path)
    assert r['tag']==tag and r['skill']==text
    for f in met.F:
        for n in (1,2):
            call=read(path.parents[4]/'requests'/tag/'inner'/f/(str(n)+'.json'))['request']
            assert call['model']==env.MODEL and call['seed']==c.x.evalseed(s,role,j,f,n)
            assert call['messages'][-1]['content']==c.inner.prompt(text,f,r['trials'][f][0] if n==2 else None)
    return r

class Standard(c.x.Env):
    """Compute the operator seed as in the informed branch for an identical pre-context request key."""
    def __init__(self,s,j):
        super().__init__('opt',s,'simple',36,3,j)
        self.run_key+='-context-only-native'
        self.key=f'ops/native/{s}/{j}'
        self.peer=f'ops/informed/{s}/{j}/'+read(home(s)/'informed'/str(j)/'protocol.json')['prefix']
    def llm(self,tag,prompt,system='Return only the requested response.',temperature=.7,max_tokens=2200):
        assert '/optimizer/'in tag
        peer=self.peer+'optimizer/'+tag.split('/optimizer/',1)[1]
        seed=int(env.digest(peer)[:7],16)
        # Same native request before appending extra context.
        return c.inner.call(self.key+'/'+tag,prompt,seed,system,temperature,max_tokens,phase='operator-opt',kind='operator')
def sign(s):
    h=home(s)
    assert (h/'end.json').exists()
    return dict(seed=s,experiment='native-vs-informed',parent=env.digest(read(h/'end.json')),
                paper_protocol=env.digest(t.verify()),worker=c.sha(Path(__file__)),starter=env.digest(c.S0))
def run(s):
    folder=root(s);folder.mkdir(exist_ok=True,parents=True)
    with c._lock_file(folder/'run.lock'):
        lock(folder/'design.json',sign(s))
        if (folder/'done.json').exists():return
        c.inner.D=c.x.D=folder
        c.inner.health=c.x.health=guard
        c.x.implementation=implementation
        t.active=s
        env.evaluation.TASKS=t.interface(True)
        guard()
        env._GW=t.Ledger(folder)
        docs=[]
        for j in range(3):
            dest=folder/'native'/str(j)
            out=c.opt.run(Standard(s,j),s,j,c.S0,dest,4)
            hist=read(dest/'history.json')
            assert len(hist)==12 and hist[0]['skill']==c.S0 and hist[-1]['skill']==out['skill']
            docs.append(out['skill'])
            print('chain',s,j,flush=True)
        docs={'native':docs}
        lock(folder/'frozen.json',docs)
        refs,jobs=t.draw_keys(s,docs)
        todo=list(jobs);random.Random(5613+s).shuffle(todo)
        def process(tag):
            j,text=jobs[tag]
            assert implementation(s,t.ROLE,j,text)['tag']==tag
        with ThreadPoolExecutor(2)as pool:list(pool.map(process,todo))
        hold=t.panel(s)
        for tag in todo:
            guard()
            imp=read(lookup(s,tag))
            dest=folder/'scored'/(env.digest(tag)+'.json')
            z,err=c.assess.score_draw(imp['sources'],hold,env,output=FOLDER/'evaluation')
            assert len(z)==120 and sum(r==-100 for r in z)==len(err)
            lock(dest,dict(tag=tag,stamp=env.digest(imp),selection=imp['selection'],scores=z,errors=err))
        lock(folder/'done.json',dict(seed=s,refs=refs))
        print('done',s)
def summary(s):
    b=root(s)
    assert read(b/'design.json')==sign(s)
    docs=read(b/'frozen.json')
    refs,jobs=t.draw_keys(s,docs)
    grid=refs['native']
    assert len(jobs)==9 and read(b/'done.json')['refs']==refs
    data={}
    for tag,(j,doc) in jobs.items():
        z=read(b/'scored'/(env.digest(tag)+'.json'))
        imp=read(lookup(s,tag))
        assert imp['skill']==doc and z['stamp']==env.digest(imp) and z['selection']==imp['selection']
        data[tag]=z
    q,w=[np.array([[data[tag][k]for tag in g]for g in grid])for k in ('scores','selection')]
    result,fams=met.evaluate(q,w)
    ledger=probe_summary.ledger(b)
    other=probe_summary.ledger(home(s))
    charged={k:v for k,v in ledger.items()if k.startswith('requests/ops/')}
    own=set(charged)
    train=set()
    common=0
    earlier=0
    for j in range(3):
        hist=read(b/'native'/str(j)/'history.json')
        assert len(hist)==12 and hist[-1]['skill']==docs['native'][j]
        train.update(r['proposed_tag']for r in hist if r['proposed_tag'])
        peer=f"requests/ops/informed/{s}/{j}/"+read(home(s)/'informed'/str(j)/'protocol.json')['prefix']
        expected=t.common_info(t.plan(s)[-1]in ('prior','transfer'))+'\n\n'
        for k in charged:
            if not k.startswith(f"requests/ops/native/{s}/{j}/"):continue
            match=peer+'optimizer/'+k.split('/optimizer/',1)[1]
            req=read(b/k)['request']
            assert not req['messages'][-1]['content'].startswith(expected)
            assert req['seed']==int(env.digest(match.removeprefix('requests/'))[:7],16)
            if match in other:
                second=read(home(s)/match)['request']
                assert req['seed']==second['seed'] and second['messages'][-1]['content'].startswith(expected)
                common+=1
                earlier+=int(second['messages'][-1]['content']==expected+req['messages'][-1]['content'])
    assert 3<=len(train)<=36
    for tag in train|set(jobs):
        path=lookup(s,tag).parents[4]
        for f in met.F:
            for n in (1,2):
                key=f'requests/{tag}/inner/{f}/{n}.json'
                if path==b:
                    own.add(key);charged[key]=ledger[key]
                else:charged[key]=other[key]
    assert set(ledger)==own
    budget=probe_summary.tokens(charged,charged)
    physical=probe_summary.tokens(own,ledger)
    otherfields={f+'_set':r[0]['set']for f,r in zip(met.F,fams)}
    return dict(seed=s,**result,**otherfields,**budget,train_draws=len(train),tokens=budget['total_tokens'],
                identical_operator_tags=common,matched_inputs=earlier,paid_calls=len(own),paid_tokens=physical['total_tokens'])
def analyze():
    done=[s for s in CONF if (root(s)/'done.json').exists()]
    if '--final'in sys.argv:assert done==list(CONF)
    if not done:return print('pending')
    rows=[summary(s)for s in done]
    stats=list(scoring.subsets([dict(method='native',**a)for a in rows],('method',)))
    data=list(__import__('csv').DictReader((HERE/'tables/confirm_seeds.csv').open()))
    pairs=[]
    for arm in ('informed',t.plan(done[0])[-1]):
        by={int(v['seed']):v for v in data if v['method']==arm}
        for k in (*met.KEYS,'tokens','tsp_set','cvrp_set','bp_set'):
            pairs.append(dict(first=arm,second='native',metric=k,**met.paired([float(by[r['seed']][k])-r[k]for r in rows])))
    scoring.out('context_seeds',rows);scoring.out('context_summary',stats);scoring.out('context_pairs',pairs)
    print(done,*(f"{k} {stats[0][k]:.3f}"for k in ('set','gain','held_gain','tokens')))
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='report':analyze()
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    elif sys.argv[1]=='check':
        assert len(t.verify()['panels'])==2
        print('No model calls. Protocol intact.')
    else:
        ids=list(map(int,sys.argv[1:]))
        assert len(ids)==len(set(ids))and ids
        assert all(s in CONF and (home(s)/'end.json').exists() for s in ids)
        os.nice(12)
        def work(s):
            b=root(s);b.mkdir(exist_ok=True,parents=True)
            with (b/'run.log').open('a',buffering=1)as stream:
                p=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=stream,stderr=subprocess.STDOUT)
            print(s,p.returncode,flush=True);return p.returncode
        with ThreadPoolExecutor(3)as pool:v=list(pool.map(work,ids))
        raise SystemExit(int(any(v)))
