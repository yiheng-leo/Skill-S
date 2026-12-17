"""Run matched follow-ups. Separate readout, seed scope, resource ceiling and cache."""
import os,sys,random,shutil,time,itertools,json,hashlib
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import proposal
from proposal import c,env,st
from core import read,lock,write,S0
import candidates,selection,metrics_abc
HERE=Path(__file__).resolve().parent
DEV=(91501,91502,91503)
CONF=tuple(range(91701,91707))
VAR=('rewrite','prior','transfer')
ALL=('set','opt','informed','start')+VAR
NS=('skills-development-20261216-v1','skills-replication-20261216-v1')
ROLE='follow_readout'
ORIGINAL_TASKS=dict(env.evaluation.TASKS)
FACTS={
    'tsp':'At a decision, current is the already visited node where the route now stands. Neither current nor the depot occurs in unvisited. This tuple is nonempty. Pick exactly one member. The evaluator closes the final tour.',
    'cvrp':'At a decision, current has already been served or is the depot. It is absent from unvisited. The tuple is nonempty and contains only remaining feasible customers. Other customers may still need service. At the depot choose a customer. Away from the depot, returning to the depot is also legal.',
    'bp':'All supplied bins can fit the current item. The last entry is the new bin, including when it is the only choice. Return a list or tuple of exactly len(bins) finite real numbers. No infinities, NaNs, pairs, or bin indices. Do not sort future arrivals or assume access to them.'
}
def interface(clarified):
    return {k:orig+('\n'+FACTS[k]if clarified else '')for k,orig in ORIGINAL_TASKS.items()}
def panel(s):
    return c.assess.make_panel(env.benchmarks,panel_key=NS[int(s in CONF)])
def home(s):
    assert s in DEV+CONF
    return HERE/f'seed-{s}'
def guard():
    if any((p/'STOP').exists() for p in (c.HERE,c.OLD,HERE)) or shutil.disk_usage(HERE).free<40.25*2**30:
        raise RuntimeError('STOP marker or disk floor')
    c.ORIGHEALTH()

def verify(seal=False):
    assert __debug__
    c.verify()
    prior=read(c.HERE/'design.json')
    data=[*env.CASES['design'],*env.CASES['selection'],*c.panel(),*c.panel(1),*read(c.x.ROOT/'lace-rounds-v1/instances.json')['cases']]
    for s in c.OLD_SEEDS:data.extend(c.x.panel(s))
    for s in (DEV[0],CONF[0]):
        t=panel(s)
        assert len(t)==120 and all(t[i]['family']==c.inner.F[i//40] for i in range(120))
        assert set(Counter((v['family'],v['size'],v['group'])for v in t).values())=={10}
        data.extend(t)
    ids=[env.digest({k:v for k,v in item.items()if k not in ('id','seed','size','group')})for item in data]
    assert len(ids)==len(set(ids))
    saved={f'{s}/{method}':c.sha(c.base(s)/'exports'/f'{method}-36.json')for s in DEV for method in ('set','opt')}
    files=[HERE/x for x in ('protocol.md','blind.py','proposal.py','trial.py','scoring.py','dispatch.py')]
    files+=[c.HERE/x for x in ('metrics_abc.py','candidates.py','selection.py')]
    sig=dict(protocol={str(f.relative_to(HERE.parent)):c.sha(f)for f in files},
             interface_sha=[env.digest(interface(x)) for x in (False,True)],
             model=env.MODEL,panels={n:env.digest(panel(s))for n,s in zip(NS,(DEV[0],CONF[0]))},
             training=env.digest(env.CASES),data_cases=len(ids),base=env.digest(prior),development=saved,
             starter=env.digest(S0),seeds=[list(DEV),list(CONF)])
    manifest=HERE/'manifest.json'
    if seal or manifest.exists():
        with c._lock_file(HERE/'.manifest'):
            lock(manifest,sig)
    return sig

class Ledger(c.cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir).parts
        assert rel[0]=='requests' and rel[1] in ('impl','ops')
        assert int(rel[3])==active
        if rel[1]=='impl':assert rel[2] in ('train',ROLE)
        phase='readout' if rel[2]==ROLE else 'train'
        return super().request(payload,path,kind,f'follow-{active}/'+phase)

def record(s,tag):
    root=home(s)
    path=root/(tag+'.json')
    if s in DEV and tag.startswith('impl/train/'):
        prev=c.cached(s,tag)
        if prev.exists():
            assert not path.exists()
            return prev
    return path

def implementation(s,role,j,text):
    assert active==s and role in ('train',ROLE)
    guard()
    tag=f'impl/{role}/{s}/{j:03d}/'+env.digest(text)[:24]
    path=record(s,tag)
    if path.exists():
        saved=read(path)
        assert saved['tag']==tag and saved['skill']==text
        if not path.is_relative_to(home(s)):
            root=path.parents[4]
            for f,n in itertools.product(c.inner.F,(1,2)):
                req=read(root/'requests'/tag/'inner'/f/f'{n}.json')['request']
                assert req['seed']==c.x.evalseed(s,role,j,f,n) and req['model']==env.MODEL
                assert req['messages'][-1]['content']==c.inner.prompt(text,f,saved['trials'][f][0]if n==2 else None)
        return saved
    return c.BASEIMPL(s,role,j,text)

def start(s):
    global active
    active=s
    env.evaluation.TASKS=interface(s in CONF)
    assert c.x.Env.evaluation.TASKS==interface(s in CONF)
    p=home(s)
    c.inner.D=c.x.D=p
    c.inner.health=c.x.health=guard
    c.x.implementation=implementation
    guard()
    env._GW=Ledger(p)
    print('guard',read(p/'resource.json'),flush=True)

def common_info(prior):
    parts=["Context for the skill writer. The implementation agent sees one of these interfaces plus the skill.","\n".join(env.evaluation.TASKS.values()),env.evaluation.CONTRACT,
           "Each independent implementation gets two code drafts. Draft 2 receives the first program and its feedback. Only one program is retained by design performance. Each problem uses a separate program. The agent must use legal actions and return finite scores. It cannot access unknown future input."]
    if prior:parts.append("Optional algorithm-design suggestion available equally to each optimizer: "+proposal.PRIOR)
    return "\n".join(parts)
class Informed(c.x.Env):
    def __init__(self,s,j,prior):
        super().__init__('opt',s,'simple',36,3,j)
        self.key=f'ops/informed/{s}/{j}'
        self.run_key+='-info-'+str(prior)
        self.instruction=common_info(prior)
    def llm(self,tag,prompt,**kwargs):
        return super().llm(tag,self.instruction+'\n\n'+prompt,**kwargs)

def fit(s,method):
    work=home(s)
    assert method in ALL
    frozen=work/'exports'/f'{method}.json'
    if frozen.exists():return read(frozen)
    guard()
    if method=='start':
        docs=[S0]*3
    elif s in DEV and method in ('set','opt'):
        docs=read(c.base(s)/'exports'/f'{method}-36.json')
    elif method in ('opt','informed'):
        docs=[]
        for j in range(3):
            out=work/method/str(j)
            h=Informed(s,j,plan(s)[-1] in ('prior','transfer')) if method=='informed' else c.x.Env('opt',s,'simple',36,3,j)
            r=c.opt.run(h,s,j,S0,out,4)
            hist=read(out/'history.json')
            assert hist[0]['skill']==S0 and len(hist)==12 and hist[-1]['skill']==r['skill']
            docs.append(r['skill'])
            print('chain',s,j,flush=True)
    elif method=='set':
        h=c.x.Env('set',s,'simple',36,3,0)
        docs=st.run(h,s,S0,work/method,36)
    else:
        h=proposal.Env(s,method)
        docs=proposal.run(h,s,S0,work/method,36)
    assert len(docs)==3 and all(v.strip()for v in docs)
    frozen.parent.mkdir(exist_ok=True)
    lock(frozen,docs)
    print('export',s,method,len(set(docs)),[len(v)for v in docs],flush=True)
    return docs

def state(s,method):
    if s in DEV and method=='set':return candidates.data(s,'set')
    return read(home(s)/method/'state.json')

def plan(s):
    if s in DEV:return ['start','set','opt',*VAR]
    chose=read(HERE/'choice.json')
    assert chose['method'] in VAR
    assert chose['manifest']==env.digest(read(HERE/'manifest.json'))
    return ['start','set','informed',chose['method']]

def auxiliary(s,method):
    m=state(s,method)
    members=m['members'][:18]
    byid={x['id']:x for x in members}
    anchor=max((byid[j] for j in m['rounds'][5]['ids']),key=lambda v:v['individual'])
    pool=selection.pooled(members,check=True)
    return {'same':[anchor['skill']]*3,**{k:[x['skill']for x in pool[k]]for k in ('match','top')}}

def postprocessed(s):
    # A separate challenger. It never changes what the pinned trainer emits.
    import numpy as np
    prefix=home(s)/'informed' if s in CONF else None
    seen={}
    for j in range(3):
        folder=prefix/str(j)if prefix else c.optpath(s,36,j)
        for step in read(folder/'history.json'):
            tag=step['proposed_tag']
            if not tag:continue
            r=read(record(s,tag))
            if r['skill'] not in seen or tag<seen[r['skill']]['tag']:
                seen[r['skill']]=r
    members=sorted(seen.values(),key=lambda r:r['tag'])
    if len(members)<3:
        tags=[]
        for j in range(3):
            folder=prefix/str(j) if prefix else c.optpath(s,36,j)
            tags.append(read(folder/'history.json')[-1]['tag'])
        return [read(record(s,tag))for tag in tags]
    scores=np.array([m['design']+m['selection']for m in members])
    combos=np.array(list(itertools.combinations(range(len(members)),3)))
    missed=(scores[:,:84]==-100).any(1)[combos].sum(1)
    combos=combos[missed==missed.min()]
    def prefer(a):return (a[...,:84].mean(-1)+a[...,84:].mean(-1))/2
    maxima=np.max(scores[combos],axis=1)
    order=prefer(maxima)
    singles=prefer(scores)[combos].mean(-1)
    winner=max(range(len(combos)),key=lambda i:(order[i],singles[i]))
    return [members[i]for i in combos[winner]]

def freeze(s):
    docs={m:read(home(s)/'exports'/f'{m}.json')for m in plan(s)}
    if s in CONF:
        docs.update(auxiliary(s,plan(s)[-1]))
        docs['postopt']=[m['skill']for m in postprocessed(s)]
    frozen=dict(seed=s,docs=docs,train=env.digest(env.CASES),panel=env.digest(panel(s)),readout=ROLE)
    lock(home(s)/'frozen.json',frozen)
    return frozen

def draw_keys(s,texts):
    jobs={}
    refs={}
    for name,docs in texts.items():
        occ=Counter()
        refs[name]=[]
        for v in docs:
            block=[]
            for r in range(3):
                j=3*occ[v]+r
                tag=f'impl/{ROLE}/{s}/{j:03d}/'+env.digest(v)[:24]
                assert jobs.setdefault(tag,(j,v))==(j,v)
                block.append(tag)
            occ[v]+=1
            refs[name].append(block)
        assert len({t for b in refs[name]for t in b})==9
    return refs,jobs

def score(s,tag,hold):
    guard()
    imp=read(record(s,tag))
    assert imp['tag']==tag
    dest=home(s)/'scored'/(tag.replace('/','_')+'.json')
    sig={'tag':tag,'panel':env.digest(hold),'implementation':env.digest(imp)}
    if dest.exists():
        old=read(dest)
        assert all(old[k]==v for k,v in sig.items())
        return
    v,err=c.assess.score_draw(imp['sources'],hold,env,output=HERE/'evaluation')
    assert len(v)==120 and sum(z==-100 for z in v)==len(err)
    write(dest,dict(**sig,scores=v,selection=imp['selection'],errors=err))

def test(s):
    import blind
    frozen=freeze(s)
    lock(home(s)/'retrieval.json',blind.learn(sys.modules[__name__],s,frozen))
    refs,jobs=draw_keys(s,frozen['docs'])
    keys=list(jobs);random.Random(5613+s).shuffle(keys)
    print('new code searches',len(keys),flush=True)
    def task(t):
        j,doc=jobs[t]
        assert implementation(s,ROLE,j,doc)['tag']==t
    with ThreadPoolExecutor(2) as pool:
        for i,_ in enumerate(pool.map(task,keys)):
            if i%8==0:print('implementation',i+1,len(keys),flush=True)
    hold=panel(s)
    for i,k in enumerate(keys):
        score(s,k,hold)
        if i%8==0:print('score',i+1,len(keys),flush=True)
    lock(home(s)/'end.json',dict(frozen=env.digest(frozen),refs=refs))
    print('complete',s,flush=True)
def train_order(s):
    methods=plan(s)
    other=methods[3:] if s in DEV else methods[1:]
    shift=(s%100-1)%3
    return (methods[:3]if s in DEV else ['start'])+other[shift:]+other[:shift]
def run(s):
    p=home(s);p.mkdir(exist_ok=True)
    with c._lock_file(p/'run.lock'):
        start(s)
        for m in train_order(s):fit(s,m)
        test(s)

