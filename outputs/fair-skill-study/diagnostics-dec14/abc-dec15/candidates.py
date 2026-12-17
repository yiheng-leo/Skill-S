"""Live population, generation and nonadaptive controls for A/B/C.
All program requests under a seed share the original ordinal seed map.
"""
import core as c
from core import x,env,S0,st,read,write,lock,base,guard,HERE,OLD
import numpy as np
from pathlib import Path
from contextlib import nullcontext
from statistics import fmean
import hashlib,sys,time,json
def dstate(s,kind):
    return base(s)/kind/'state.json'
def data(s,k):
    p=dstate(s,k)
    if p.is_file():return read(p)
    if k=='set' and s in c.OLD_SEEDS:return read(c.oldstate(s))
    raise FileNotFoundError(p)
def tag(s,i):
    return f'set/{s}/{i:02d}'
def ordinary(s):
    return x.Env('set',s,'simple',144,3,0)

class Harness(x.Env):
    def __init__(self,s,kind):
        super().__init__('set',s,'simple',144,3,0)
        self.reference=self.key
        self.key=f'ops/abc-{kind}/{s}/0'
        self.kind=kind
    def llm(self,tag,prompt,system='Return only the requested response.',temperature=.7,max_tokens=2200):
        proto=self.reference+'/'+tag
        seed=int(env.digest(proto)[:7],16)
        # Pair sampling by ordinal, independent of operator, and use the very same
        # output if the scientific inputs and request are identical.
        current=self.key+'/'+tag
        orig=f'ops/abc-set/{self.s}/0/'+tag
        for home,n in ((OLD,proto),(base(self.s),orig)):
            p=home/'requests'/(n+'.json')
            if not p.exists():continue
            raw=read(p)
            params=dict(model=env.MODEL,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],
                         seed=seed,user='fair-study-'+str(seed),temperature=temperature,max_tokens=max_tokens)
            if params==raw['request']:
                self.last_request=(str(home.relative_to(OLD)),n)
                return (raw['completion']['choices'][0]['message'].get('content') or '').strip()
        self.last_request=(str(base(self.s).relative_to(OLD)),current)
        return c.inner.call(current,prompt,seed,system,temperature,max_tokens,phase='operator-set',kind='operator')

def independent(h,t):
    # No scores, families seen only through the same interface specifications.
    goal=("Independently design one operational variant of the starting guidance. "
          "Choose a concrete, reusable decision rule. Reason about when it may help, "
          "and state its trigger, bounded computation, fallback and tie breaking. "
          "Use only observable inputs. Aim to improve the stated objective. "
          "The full document must contain 350 to 4400 characters. You may replace the whole text.")
    prompt='\n\n'.join([goal,'Each new agent sees one of these interfaces:\n'+'\n'.join(h.evaluation.TASKS.values()),
                       h.evaluation.CONTRACT,'Starting text to edit:\n'+st._number(S0),'Return the edits as JSON.'])
    raw=h.llm(t+'/propose',prompt,system=st.mechanism.SYSTEM,temperature=.45,max_tokens=950)
    return 'independent',['s01'],st.mechanism.parse(raw,S0)

def retain(previous,new,g,wide):
    snap=st._snapshot(g,previous,new)
    selected=snap['ids'].copy()
    if wide and g>0:
        used={m['skill']for m in previous+new if m['id'] in selected}
        spare=[m for m in previous+new if m['id']not in selected]
        # Distinct texts get first priority. Fill remaining positions only
        # from already-evaluated duplicates if the whole pool is too small.
        fresh=[m for m in spare if m['skill'] not in used]
        if fresh:
            reserve=[m['id']for m in st._choose(fresh)]
        else:reserve=[]
        reserve.extend([m['id']for m in spare if m['id'] not in reserve][:3-len(reserve)])
        assert len(reserve)==3
        selected+=reserve
    snap['population']=selected
    return snap

def live(s,kind,g,previous):
    if kind!='wide' or len(previous)<=3:return previous
    key=['abc-wider-parents-20261215',s,g]
    rng=np.random.default_rng(int(env.digest(key)[:13],16))
    idx=sorted(map(int,rng.choice(len(previous),3,replace=False)))
    return [previous[j]for j in idx]

def archive(s):
    v=read(c.oldstate(s))
    assert st._config(ordinary(s),s,S0)==v['config']
    assert len(v['members'])==36 and len(v['rounds'])==12
    for i,m in enumerate(v['members']):
        for j,key in enumerate(m['cache_tags']):
            p=c.cached(s,key)
            assert p.is_relative_to(OLD/'impl')
            impl=read(p)
            assert impl['skill']==m['skill'] and m['observations'][j]==impl['design']+impl['selection']
        if i:m['request']=['.',ordinary(s).key+'/'+m['proposal_tag']]
    previous=[]
    for g,snap in enumerate(v['rounds']):
        new=v['members'][3*g:3*g+3]
        assert st._snapshot(g,previous,new)==snap
        snap['population']=snap['ids']
        snap['parent_trio']=[m['id']for m in previous]
        previous=[v['members'][int(mid[1:])-1]for mid in snap['ids']]
    for b in [36,72]:
        assert v['rounds'][b//6-1]['texts']==read(OLD/'outer'/'frozen'/f'{s}-simple-{b}-3-set.json')
    return v

def prefix(s,kind,h):
    if kind=='set' and s in c.OLD_SEEDS:state=archive(s)
    elif kind=='wide':
        doc=data(s,'set')
        assert len(doc['rounds'])>=2
        state=dict(members=doc['members'][:6],rounds=doc['rounds'][:2])
        m=state['members']
        state['rounds'][1]=dict(retain(m[:3],m[3:6],1,True),parent_trio=[x['id']for x in m[:3]])
        assert state['rounds'][1]['ids']==doc['rounds'][1]['ids']
    else:state=dict(members=[],rounds=[])
    return state
def cfg(s,kind,h):
    return dict(branch=kind,runner=c.sha(Path(__file__)),scope=env.digest(read(HERE/'design.json')),
                setup=st._config(h,s,S0))
def export(s,kind,state,b):
    dest=base(s)/'exports'
    dest.mkdir(exist_ok=True)
    lock(dest/f'{kind}-{b}.json',state['rounds'][b//6-1]['texts'])
def run(s,kind,b):
    assert kind in ('set','wide','random') and b in c.BUDGETS
    with c._lock_file(HERE/'manifest.lock'):
        lock(HERE/'candidates.lock.json',dict(sha=c.sha(Path(__file__)),protocol=c.sha(HERE/'protocol.md')))
    h=Harness(s,kind)
    p=dstate(s,kind)
    p.parent.mkdir(parents=True,exist_ok=True)
    state=read(p) if p.exists() else dict(prefix(s,kind,h),config=cfg(s,kind,h))
    assert state['config']==cfg(s,kind,h)
    if not p.exists():write(p,state)
    members,rounds=state['members'],state['rounds']
    assert len(members)-len(rounds)*3 in (0,1,2,3)
    while len(rounds)<b//6:
        g=len(rounds)
        previous=[members[int(mid[1:])-1]for mid in rounds[-1]['population']]if g else []
        parents=live(s,kind,g,previous)
        for i in range(len(members),3*(g+1)):
            guard()
            t=tag(s,i)
            h.last_request=None
            if i and kind=='random':
                op,ids,doc=independent(h,t)
            else:op,ids,doc=st._candidate(h,t,s,S0,i,parents,members)
            rec=st._evaluate(h,p.parent,t,i,op,ids,doc)
            if i:
                assert h.last_request
                rec['request']=list(h.last_request)
            rec['duplicate_of']=next((m['id'] for m in members if m['skill']==doc),None)
            members.append(rec)
            write(p,state)
        step=retain(previous,members[3*g:3*(g+1)],g,kind=='wide')
        step['parent_trio']=[r['id']for r in parents]
        rounds.append(step)
        write(p,state)
        print('finished generation',s,kind,g,step['budget'],time.strftime('%T'),flush=True)
        if step['budget'] in c.BUDGETS:export(s,kind,state,step['budget'])
    for bb in c.BUDGETS:
        if bb<=b:export(s,kind,state,bb)
    print('trained',s,kind,b,flush=True)
if __name__=='__main__':
    c.verify()
    for s in c.OLD_SEEDS:
        a=archive(s)
        for k in ['set','wide','random']:
            h=Harness(s,k)
            z=prefix(s,k,h)
            if k=='wide':
                assert len(z['rounds'][1]['population'])==6 and len(live(s,k,2,z['members']))==3
            print(s,k,len(z['members']),len(z['rounds']))
    print('Archived trios, both draws, operator inputs and wider initialization OK')

