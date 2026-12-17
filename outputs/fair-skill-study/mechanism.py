"""CS/LS over computation stages. This branch uses earlier forward runs as development data."""
from forward_run import guard,select
from forward_skill import *
import forward_skill as prior
from run_gap import Stage,fresh
from run_study import train as launch
from replicate_hybrid import lock_json
from measure_round import fetch,report
from assess import read,digest,write
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from itertools import product
from pathlib import Path
import hashlib,fcntl
OUT=ROOT/'mechanism-study'
ARCH=ROOT/'forward-study'
ARM='fair-mechanism'
OLD='fair-forward-skill'
original=env.llm
SYSTEM="""Develop a single reusable skill to guide an agent that designs constructive heuristics. Output JSON with keys "reason" (one sentence) and "changes" (1 to 3 edits). Each edit is {"start":integer, "end":integer, "text":"full replacement containing one or more lines"}. Replace a contiguous range of numbered lines of the designated parent, inclusive, or one line if start=end. Line numbers refer to the original. Keep unrelated lines intact. Escape newlines within strings. Total replacement text at most 270 words. Use concise English with precise pseudocode and termination conditions. No Python function, no headings, named benchmarks, scores or references to teammates. Preserve immutable inputs, visibility limits, executable ties and the single returned action. Include explicit guards for empty sets and zero divisors. Inner computations must be cheap and bounded. The implementer receives only the updated text and one task."""
def parse(raw,doc):
    try:
        obj=json.loads(raw[raw.index('{'):raw.rindex('}')+1]);edits=obj['changes']
        if not isinstance(edits,list) or not 1<=len(edits)<=3 or not isinstance(obj['reason'],str):return doc
        lines=doc.splitlines();stop=len(lines)+1;words=0
        for e in sorted(edits,key=lambda v:v['start'],reverse=True):
            a,b,v=e['start'],e['end'],e['text']
            if type(a)!=int or type(b)!=int or not 1<=a<=b<stop:return doc
            if type(v)!=str or not v.strip() or re.search(r'\b(?:TSP|CVRP|BP|Skill-S|SkillOpt)\b|^#',v,re.I):return doc
            stop=a;words+=len(v.split());lines[a-1:b]=v.splitlines()
        text='\n'.join(lines)
        if words>270 or not 350<=len(text)<=4400:return doc
        return text
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):return doc

def author(h,tag,g,j,old):
    op,i,k,wins,ties=prior.target(old,g,j)
    if op=='CS':
        idx=sum(1+g0%2 for g0 in range(1,g))+(j==2)
        k=(idx+int(tag.split('/')[1]))%3
        i=max(range(3),key=lambda q:(int(wins[q].sum()-wins[q,k::3].sum()),old[q]['individual']))
        ask=['Replace the core computation on this interface. Decide whether a cheap, bounded local improvement of each predicted completion before comparing first actions can help. Use a standard neighborhood suited to the structure. State the exact operations and bounds. Preserve the proposed first action in any hypothetical change.',
        'Try a different construction order. Compare consequences for jobs outside the immediate neighborhood. Use a recognized deterministic constructive algorithm suited to the constraints. Precisely define how to extract one first action.',
        'Change the way completions are compared. Look for an important decision boundary where a cheap second-level comparison of alternatives may change the first choice. Avoid recursion.'][idx//3]
        if k==2:
            ask=['Test a selective way to protect some capacity against uncertain future arrivals. Specify when to take an option ignored by the current method, when not to do it and the finite priorities returned. A blanket preference wastes resources.',
            'Try a different treatment of the distribution of remaining resources. Specify a state-dependent score based on the observed options rather than invisible future items. Give a deterministic formula.',
            'Try a rule that splits arrivals into size classes and explains which residual sizes should be kept for complementary arrivals. Avoid excessive opening.'][idx//3]
        goal='Complementary search. Other members cover easy cases. Change which action is executed, rather than changing the wording. '+ask
    else:
        goal='Local search. Check whether both implementations faithfully realized the parent. Fix the main ambiguity or improve the computation, testing a modest but actionable change. You may change an entire internal stage. Preserve strong behaviors on other inputs.'
    parent=old[i];f=FAMILIES[k]
    a=prior.data(old)[:,:,:84]
    lines=[goal,'Interfaces available separately:\n'+'\n'.join(h.evaluation.TASKS.values()),h.evaluation.CONTRACT,
       'Focus interface:\n'+h.evaluation.TASKS[f],
       'Summary for the three parents. Scores vs reference, zero is parity and -100 means invalid. Strict wins require both implementations to beat every other member on a design case.']
    for u,m in enumerate(old):
        lines.append(m['id']+' '+alg.observations(m)+'\nStrict wins: '+str({z:int(wins[u,l::3].sum()) for l,z in enumerate(FAMILIES)}))
    lines.append('Lowest conservative design results for focus interface:')
    for pos in sorted(range(k,84,3),key=a.min(1).max(0).__getitem__)[:4]:
        lines.append(h.CASES['design'][pos]['group']+' '+', '.join(f"{m['id']} ({a[u,0,pos]:+.2f},{a[u,1,pos]:+.2f})" for u,m in enumerate(old)))
    if op=='CS':
        for u,m in enumerate(old):
            if i!=u:lines.append('Other member '+m['id']+' for contrast only:\n'+m['skill'])
    else:lines.append('Two implementations of the focus interface:\n'+'\n'.join(t[:1600] for t in parent['examples'][f]))
    lines.append('Designated parent '+parent['id']+' to modify:\n'+'\n'.join(str(n)+' | '+l for n,l in enumerate(parent['skill'].splitlines(),1)))
    lines.append('Return the edits as JSON.')
    raw=h.llm(tag+'/propose','\n\n'.join(lines),system=SYSTEM,temperature=.45,max_tokens=950)
    return op,([x['id'] for x in old] if op=='CS' else [parent['id']]),parse(raw,parent['skill'])
def model(tag,*args,**kwargs):
    guard()
    if tag.startswith(ARM+'/'):
        key=tag.replace(ARM+'/',OLD+'/',1)
        seed=int(env.digest(key)[:7],16)
    else:
        p=tag.split('/')
        assert p[0]=='fair-forward-readout' and len(p)==8 and p[5]=='inner'
        seed=int(env.digest([p[0],*p[1:4],*p[-2:]])[:7],16)
    return original(tag,*args,seed=seed,**kwargs)
class Matched:
    CASES=env.CASES
    evaluation=env.evaluation
    llm=staticmethod(model)
    @staticmethod
    def evaluate(tag,text):
        prev=tag.replace(ARM+'/',OLD+'/',1)
        r=read(ROOT/'records'/(prev+'.json'))
        if text==r['skill']:
            assert r['signature']==env.digest([prev,text,'sequential'])
            if prev!=tag:
                path=ROOT/'records'/(tag+'.json')
                r=dict(r,tag=tag,signature=env.digest([tag,text,'sequential']),shared_from=prev)
                lock_json(path,r)
            return r
        return env.evaluate(tag,text)
class M(Stage):
    @property
    def out(self):return OUT/self.name
def lock():
    guard()
    hashes={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in ('mechanism.py','mechanism-study/plan.md','forward-study/locked.json','forward_skill.py','fair_shared.py','paired_train.py')}
    lock_json(OUT/'locked.json',hashes)
    return hashes
def freeze(b):
    st=M(f'cohort-{b}',tuple(range(b,b+3)),36,3,40,'','fair-forward-readout',('mechanism',))
    ref=ARCH/st.name;panel=read(ref/'instances.json')
    assert digest(panel)==read(ARCH/'locked.json')['panels'][st.name]
    lock_json(st.out/'instances.json',panel)
    slot={}
    for seed in st.seeds:
        folder=OUT/f'seed-{seed}'
        state=read(folder/'state.json');assert len(state['history'])==36
        previous=[]
        for g in range(6):
            previous=list(prior.choose(previous+state['members'][g*3:g*3+3]))
            assert [m['id'] for m in previous]==state['rounds'][g]['retained']
        assert read(folder/'final.json')['docs']==previous
        anchor=read(ref/'frozen.json')['docs']['set'][str(seed)]
        texts=[m['skill'] for m in previous]
        fill=iter(t for t in texts if t not in anchor)
        slot[str(seed)]=[t if t in texts else next(fill) for t in anchor]
    docs={'mechanism':slot}
    plan=dict(lock=digest(lock()),panel_sha=digest(panel))
    frozen=dict(plan=plan,docs=docs,signature=digest([plan,docs]))
    lock_json(st.out/'frozen.json',frozen)
    return st,frozen
def run():
    lock()
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(launch,[(f'mechanism-{s}',['-B','mechanism.py','train',str(s)]) for s in SEEDS]))
    jobs=[freeze(b) for b in (501,601)]
    by={}
    with patch.object(env,'llm',model):
        for st,frozen in jobs:
            if not (st.out/'scores.json').exists():fresh(st,frozen,2)
            for p in [ARCH/st.name,st.out]:fetch(p,by,read(st.out/'instances.json'))
    report(by,'mechanism',OUT)
if __name__=='__main__':
    if sys.argv[1]=='train':
        lock();s=int(sys.argv[2]);assert s in SEEDS
        with patch.object(alg,'choose',prior.choose),patch.object(alg,'merit',prior.merit),patch.object(env,'llm',model):
            alg.train(Matched,s,OUT/f'seed-{s}',arm=ARM,common=COMMON,starters=check_inputs(),author=author)
    elif sys.argv[1]=='run':run()
