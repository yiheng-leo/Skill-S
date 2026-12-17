"""Paired CS/LS. Typed skill with reusable procedure, editable decisions, no code execution here."""
import argparse,json,re
from pathlib import Path
from itertools import product
from statistics import fmean
from paired_train import train, observations
from skills_train import ROOT, FAMILIES, envelope, write_json
from contract_skill import render

COMMON='fair-neutral-common'
SKILLS='fair-neutral-skills'
INITIAL=[
    ('1','d[pos][k]','tight','d[current][k]','Evaluate complete trajectories using unmodified distance.'),
    ('2','d[pos][k]','gap','d[current][k]','Trust the first step more by charging its distance twice.'),
    ('1.5','d[pos][k]','tight','d[current][k]','Partially favor a low immediate cost before following a greedy continuation.'),
]
def typed(rule):
    weight,nxt,pack,away,note=rule
    text=render(weight,nxt,pack,away,note)
    # Prior failures were usually caused by wrong activation guards or invalid copies.
    text=text.replace('IF limited AND current != home: return k in U minimizing '+away+'.',
        'When demands appears in the signature, your first guard before any simulation must be:\n'
        '    if current != depot: return min(unvisited, key=lambda k: ('+away.replace('d[','distances[').replace('[home]','[depot]')+', k))\n'
        'With no demands argument always skip this guard. U is a list copied from an immutable tuple.')
    return text
def initial():return [typed(x) for x in INITIAL]
SYSTEM="""You propose one reusable decision rule for an agent. Return only one JSON object with English fields. No Python function, no external data, no named task or special benchmark in the skill. A typed pseudocode renderer will preserve the input contract, simulation loop and visibility guards. Your decisions must depend only on the arguments provided. Output fields exactly:
{"reason":"a testable one-sentence hypothesis on where it helps relative to current skills","weight":"positive decimal multiplier on the first leg only","next":"minimization expression for one candidate k during greedy completion","pack":"tight or gap","away":"ranking expression for candidate k when the load filters the visible choices","note":"one precise operational instruction or invariant, at most 45 words"}
Use d[a][b] for distances and home for the origin. next can use only pos, k, pending, d, home. away can use only current,k,home,d,capacity_left,demands. Use concise mathematical expressions in distance units with safe denominators. The note may clarify ties, adjust the continuation comparison, or give an explicit variant of the simulated policy. Do not create an unbounded inner loop or suppress simulation. A stream with hidden future can use tight (small residual) or gap (minimize maximum remaining space gap)."""
def parse(raw):
    try:
        d=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if set(d) != {'weight','next','pack','away','note','reason'}:raise ValueError
        if not all(isinstance(d[key],str) and d[key].strip() for key in ('next','reason','pack','away','note')):raise ValueError
        if len(d['note'].split())>45:raise ValueError
        weight=str(d['weight']).strip();cost=str(d['next']).strip();pack=str(d['pack']).strip();away=str(d['away']).strip();note=str(d['note']).strip()
        if not (0<float(weight)<=8 and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',weight) and pack in ('gap','tight')):raise ValueError
        if not all(0<len(x)<=145 and '\n' not in x for x in (cost,away)) or len(note)>450:raise ValueError
        return weight,cost,pack,away,note
    except (ValueError,TypeError,KeyError,AttributeError):return None

def propose(env,tag,g,j,old):
    order=sorted(old,key=lambda x:-x['individual'])
    parents=order
    prior=order[0]
    op='LS' if j==0 or (j==2 and g%2==0) else 'CS'
    if op=='LS':
        if j==2:prior=order[1+(g//2)%2]
        parents=[prior]
        test='Local search. Preserve the useful policy of '+prior['id']+' and make one targeted change. '
        if max(prior['noise'].values())>5:
            test+='First look for a rule lost in translation. Clarify the intended action or simplify that part.'
        else:test+='Test a different degree of immediate cost preference or one useful change in the greedy continuation.'
    else:
        test='Complementary search. Propose a distinct ranking or simulation rule which targets cases the existing set systematically misses. '
        test+=('Investigate whether a continuation aware of future distances or isolation changes a costly decision.' if j==1 else
               'Focus on resource balance or on how a constrained decision changes when future choices may be hidden.')
    cases=env.CASES['design'];base=envelope(old,'robust_d')
    info=[test,'Scores are relative to a fixed reference, zero is parity, -100 is a failure. For each case the robust score uses 75% mean and 25% lower of two independent implementations.']
    for m in order:
        info.append(m['id']+'\n'+m['skill']+'\n'+observations(m))
    for f in FAMILIES:
        ix=[i for i,c in enumerate(cases) if c['family']==f]
        info.append(f'{f}, mean best robust score {fmean(base[i] for i in ix):+.2f}. Hard cases:')
        for i in sorted(ix,key=base.__getitem__)[:4]:
            info.append(cases[i]['group']+' '+', '.join(f"{m['id']} {m['robust_d'][i]:.1f}" for m in order))
    focus=max(prior['noise'],key=prior['noise'].get)
    if op=='LS':
        info.append('Independent retained implementations exhibiting the most disagreement for this parent, '+focus+'\n'+'\n'.join(x[:2050] for x in prior['examples'][focus]))
    info+=['Initial defaults for formula syntax: weight 1, next d[pos][k], away d[current][k]. Reuse any definitions that need no changes.', 'Return JSON only.']
    raw=env.llm(tag+'/propose','\n\n'.join(info),system=SYSTEM,temperature=.45,max_tokens=650)
    policy=parse(raw)
    # A malformed response consumes its entire slot. Re-evaluating the parent
    # cannot make it re-enter with the new scores (first-in duplicate rule).
    text=typed(policy) if policy else prior['skill']
    return op,[x['id'] for x in parents],text
def run(seed):
    import fair_shared as env
    c=seed//100*100+1
    assert c in (301,401) and 0<=seed-c<3
    starts=json.loads((ROOT/'neutral-native'/f'cohort-{c}'/'starters.json').read_text())
    assert starts==initial()
    train(env,seed,ROOT/'neutral-skills'/f'seed-{seed}',arm=SKILLS,common=COMMON,starters=starts,author=propose)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('seed',type=int)
    run(p.parse_args().seed)
