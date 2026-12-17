"""CS/LS on general instruction lines. No patching by hand or extra inference on a failed edit."""
from itertools import combinations
import json,re,sys,time
from functools import lru_cache
from statistics import fmean
from stable_choice import swapped
import numpy as np
from unittest.mock import patch
import paired_train as alg
import fair_shared as env
from skills_train import ROOT,FAMILIES
from precision_native import OUT,SEEDS,COMMON,check_inputs,disk_guard
ARM='fair-forward-skill'
old_merit=alg.merit
SYSTEM="""You are editing ONE self-contained general skill for a fresh agent designing constructive heuristics. Give exactly one JSON object with two keys: "reason" (one sentence) and "changes" (a list of one to three objects). Each change is {"line":integer,"text":"new full replacement line in English, possibly with pseudocode"}. Line numbers refer ONLY to the designated base text. Keep unchanged lines out. Preserve meaningful indentation. No multiline strings. Do not add headings, task names, scores or references to teammates. Keep the combined replacements under 130 words. Specify an operational decision, not aspirations. The implementation agent sees only the edited skill and one interface. Use only inputs visible at the decision. No external state. All scores must be finite. Treat inputs as immutable. State a safe value for calculations over empty collections, avoid zero denominators. No full Python function. Return JSON only."""
def edit(raw,text):
    try:
        obj=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if set(obj)!=set(('reason','changes')) or not isinstance(obj['reason'],str):return text
        changes=obj['changes'];lines=text.splitlines();used=set()
        if not isinstance(changes,list) or not 1<=len(changes)<=3:return text
        words=0
        for c in changes:
            if set(c)!={'line','text'}:return text
            i=c['line'];v=c['text']
            if type(i)!=int or not 1<=i<=len(lines) or i in used:return text
            if not isinstance(v,str) or not v.strip() or len(v.splitlines())!=1 or '\n' in v or '\r' in v:return text
            if re.search(r'\b(?:tsp|cvrp|bp|skill-s|skillopt)\b|^#',v,re.I):return text
            used.add(i);words+=len(v.split());lines[i-1]=v
        val='\n'.join(lines)
        if words>130 or len(val)>4000:return text
        return val
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):return text

@lru_cache(None)
def obs(tags,skill):
    rows=[json.loads((ROOT/'records'/(t+'.json')).read_text()) for t in tags]
    assert all(m['skill']==skill and m['tag']==t for t,m in zip(tags,rows))
    arr=np.asarray([m['design']+m['selection'] for m in rows],float)
    assert arr.shape==(2,120) and np.isfinite(arr).all()
    return arr
def data(team):
    return np.stack([obs(tuple(m['tags']),m['skill']) for m in team])
def merit(team):
    return (old_merit(team)+swapped(data(team)))/2
def rank(team):
    return -int((data(team)[:,:,:84]==-100).any(axis=(1,2)).sum()),merit(team),fmean(m['individual'] for m in team)
def choose(pool):
    found={}
    for m in pool:found.setdefault(m['skill'],m)
    return max(combinations(found.values(),min(3,len(found))),key=rank)
def target(team,g,j):
    a=data(team)[:,:,:84]
    # A strict repeatable win needs both versions to beat either version of all other members.
    worst=a.min(1);best=a.max(1)
    margins=np.stack([worst[i]-np.delete(best,i,0).max(0) for i in range(len(team))])
    wins=(margins>1.e-9)
    eq=np.ptp(a.reshape(-1,84),axis=0)<1.e-9
    op='LS' if j==0 or (j==2 and g%2==0) else 'CS'
    # In ties prefer later coverage of a different family using the generation counter.
    coverage=[int(wins[:,k::3].sum()) for k in range(3)]
    tied=[int(eq[k::3].sum()) for k in range(3)]
    order=sorted(range(3),key=lambda k:(-tied[k],coverage[k],(k+g)%3))
    if op=='CS':
        focus=order[j-1]
        i=max(range(len(team)),key=lambda i:(int(wins[i].sum()-wins[i,focus::3].sum()),team[i]['individual']))
    else:
        i=sorted(range(len(team)),key=lambda i:(-int(wins[i].sum()),-team[i]['individual']))[0 if j==0 else 1]
        noise=np.abs(a[i,0]-a[i,1])
        focus=max(range(3),key=lambda k:(float(noise[k::3].mean()),int(wins[i,k::3].sum()),(k+g)%3))
    return op,i,focus,wins,tied

def author(h,tag,g,j,old):
    op,i,k,wins,ties=target(old,g,j)
    parent=old[i];f=FAMILIES[k]
    goal=('Complementary search. Look for a missing action or a tradeoff. Try a different decision even if it loses on some cases that others can already solve. Inspect every legal option, including any that the existing instructions never use. Identify a concrete condition under which to depart from the common action. Preserve the strong decisions on unrelated inputs.'
        if op=='CS' else 'Local search. Refine this parent without losing its distinctive wins. Reduce disagreement between two independent implementations or improve a rule for choosing an action. Change one mechanism.')
    lines=[goal,'Focus interface: '+h.evaluation.TASKS[f]+'\n'+h.evaluation.CONTRACT,
        'A repeatable win is an instance where the worse of both implementations beats the best implementation of every other member. Counts on design cases only. Zero score is parity with a reference. Failure is -100.']
    for u,m in enumerate(old):
        lines.append(m['id']+' '+alg.observations(m)+'\nRepeatable wins by interface: '+str({z:int(wins[u,l::3].sum()) for l,z in enumerate(FAMILIES)}))
    a=data(old)[:,:,:84]
    lines.append(f'For {f} all implementations give identical scores on {ties[k]} of 28 design instances. First four lowest team floors:')
    for idx in sorted(range(k,84,3),key=a.min(1).max(0).__getitem__)[:4]:
        lines.append(h.CASES['design'][idx]['group']+' '+', '.join(f"{m['id']} ({a[u,0,idx]:+.2f},{a[u,1,idx]:+.2f})" for u,m in enumerate(old)))
    if op=='CS':
        for u,m in enumerate(old):
            if u!=i:lines.append('Other member '+m['id']+' for comparison only:\n'+m['skill'])
    else:
        lines.append('Two implementations of the focused interface:\n'+'\n'.join(s[:1600] for s in parent['examples'][f]))
    lines.append('Designated base '+parent['id']+' to edit. Preserve unaffected lines:\n'+'\n'.join(str(n)+' | '+l for n,l in enumerate(parent['skill'].splitlines(),1)))
    lines.append('Return the reason and changes as JSON.')
    raw=h.llm(tag+'/propose','\n\n'.join(lines),system=SYSTEM,temperature=.45,max_tokens=650)
    return op,([x['id'] for x in old] if op=='CS' else [parent['id']]),edit(raw,parent['skill'])
def train(s):
    assert s in SEEDS
    start=check_inputs()
    original=env.llm
    def llm(*a,**kw):
        disk_guard()
        return original(*a,**kw)
    with patch.object(alg,'choose',choose),patch.object(alg,'merit',merit),patch.object(env,'llm',llm):
        alg.train(env,s,OUT/f'seed-{s}'/'set',arm=ARM,common=COMMON,starters=start,author=author)
if __name__=='__main__':train(int(sys.argv[1]))
