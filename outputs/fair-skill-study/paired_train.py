"""Evolution of a three-skill portfolio with cold restarts and a design-only prior."""
from itertools import combinations
import json, argparse, fcntl
from statistics import fmean
from skills_train import ROOT,FAMILIES,write_json,envelope,design_evidence

SYSTEM="""Design ONE standalone English skill for a fresh agent writing deterministic constructive heuristics. Output the skill only, in roughly 220-450 words. Use one organizing principle based on information and action availability, never headings per problem, labels, benchmark IDs, past scores, or mentions of teammates. Write direct operational instructions. Specify legal inputs, the complete calculation of each action's value, ties, a safe fallback and a quick self-check. Compact pseudocode is allowed. Do not give full Python. The skill is immutable during the subsequent two-draft search. Define behavior richly enough to reproduce it from scratch without external context."""
PRIOR="""Shared working knowledge, distilled from previous design-only drafts. Complete the visible work rather than stopping after a fixed number of steps. Try each feasible first move on its own copy. Pay for that move, then repeatedly serve the nearest feasible remaining job until all visible jobs are visited. Include each forced return and final closure exactly once. On running out of feasible jobs, return and reset the load without discarding pending jobs. Compare full simulated cost, execute only the best first move, and plan again. With no load limit simulate at every decision. With a load limit, the list can hide work away from the origin: simulate at the origin (current load equals full capacity), otherwise go to the nearest feasible job. Avoid double-counting unless testing a deliberate alternative. In a stream with no future view, never open a new resource if a feasible existing one is available. Prefer the tightest fit. An alternative tries each placement, sorts all resulting visible capacities including the fresh option and zero, minimizes the maximum adjacent gap, then uses tight fit. Highest score selects the action, so negate costs. These are hypotheses, not mandatory solutions."""
IDEAS=[
'Distill the full greedy completion described in the knowledge, exactly. Use the simple tight-fit streaming fallback. Include each activation condition explicitly.',
'Test whether charging the first move twice during full greedy completion helps when long first moves are risky. Try the minimax-gap rule in an unseen stream. Preserve visibility constraints.',
'Test a genuinely different view of the path: form a sequence by insertion or use a different greedy continuation, not simply a different weight. Derive an executable first action.',
'Seek a different sequence of actions by letting a costly-to-reach cluster or job influence the next move. Preserve accurate reset costs and a feasible fallback.',
'Test a new deterministic way to complete candidate actions, such as alternating orientation or scoring a reversal improvement. Avoid nested recursive rollouts and keep it fast.',
]
def observations(m):
    return '\n'.join(f"{f}: two independent retained means {m['means'][f]}, average absolute case disagreement {m['noise'][f]:.2f}" for f in FAMILIES)

def propose(env,tag,g,j,old):
    ranked=sorted(old,key=lambda x:x['individual'],reverse=True)
    agenda=[SYSTEM,PRIOR,'The following are exact interfaces used by the agent, one at a time:',*env.evaluation.TASKS.values(),env.evaluation.CONTRACT,
            'Descriptive statistics use only design rows. Zero matches the reference and -100 denotes failure. Independent drafts here refer to two cold searches of two sequential versions each.']
    cases=env.CASES['design']
    agenda.append(design_evidence(ranked,cases))
    for m in ranked:
        agenda.append(m['id']+'\n'+m['skill']+'\n'+observations(m))
    if j==0 or (j==2 and g%2==0):
        op='LS'
        p=ranked[0] if j==0 else ranked[1+g//2%2]
        parents=[p['id']]
        f=max(FAMILIES,key=p['noise'].get)
        edit=('Keep the underlying mechanism fixed. Clarify ambiguous signs, wrong activation conditions, and simulation boundaries. Specify what must remain unchanged.' if p['noise'][f]>5 else
              'Change just one action rule or completion strategy. Preserve the dependable parts. Explain precisely how an agent should compute it.')
        if g==1:
            edit='Extend its short lookahead into a full simulation of visible work. Be exact about reset and terminal costs. Specify how to preserve it on revision.'
        agenda.append(f"Local search on {p['id']}. {edit} These two implementations of it on {f} disagree most or tie for that distinction. Diagnose what the skill should state more precisely.\n"+'\n'.join(x[:2900] for x in p['examples'][f]))
    else:
        op='CS'; parents=[m['id'] for m in ranked]
        k=(g-1 if j==1 else g)%len(IDEAS)
        team=envelope(old,'design_both')
        low=[]
        for f in FAMILIES:
            indices=[i for i,c in enumerate(cases) if c['family']==f]
            for i in sorted(indices,key=team.__getitem__)[:3]:
                low.append(f"{f} {cases[i]['group']} "+', '.join(f"{m['id']} {m['design_both'][i]:+.1f}" for m in ranked))
        agenda.append("Complementary search. Where a teammate is weak, generate a genuinely different decision. Do not merely reproduce a teammate. State the condition that changes the chosen action. "+IDEAS[k]+"\nObserved low team cases:\n"+'\n'.join(low))
    agenda.append('Output a single reusable skill. The hypothesis should result in a concrete decision that can be verified in two new independent implementations.')
    text=env.llm(tag+'/propose','\n\n'.join(agenda),system=SYSTEM,temperature=.4,max_tokens=1100).strip()
    if not text:raise ValueError('Missing proposal')
    return op,parents,text

def avg(a,b):return [(x+y)/2 for x,y in zip(a,b,strict=True)]
def low(a,b):return [0.75*(x+y)/2+0.25*min(x,y) for x,y in zip(a,b,strict=True)]
def member(env,rs,tags,mid,skill,op,parents):
    a,b=rs
    assert all(x['skill']==skill and x['mode']=='sequential' for x in rs)
    rec=dict(id=mid,skill=skill,operator=op,parents=parents,eval_tag=tags[0],tags=tags,
             design_both=avg(a['design'],b['design']),selection=avg(a['selection'],b['selection']),
             robust_d=low(a['design'],b['design']),robust_s=low(a['selection'],b['selection']),
             means={},noise={},examples={})
    rec['individual']=(fmean(rec['robust_d'])+fmean(rec['robust_s']))/2
    for j,f in enumerate(FAMILIES):
        rec['means'][f]=[round(fmean(x['design'][j::3]),3) for x in rs]
        rec['noise'][f]=fmean(abs(x-y) for x,y in zip(a['design'][j::3],b['design'][j::3],strict=True))
        rec['examples'][f]=[x['sources'][f] or x['trials'][f][0]['error'] for x in rs]
    return rec
def merit(team):
    return (fmean(envelope(team,'robust_d'))+fmean(envelope(team,'robust_s')))/2
def choose(pool):
    unique={}
    for m in pool:unique.setdefault(m['skill'],m)
    return max(combinations(unique.values(),min(3,len(unique))),key=lambda c:(merit(c), fmean(m["individual"] for m in c)))

def train(env,seed,folder,arm='fair-paired',common='fair-common',starters=None,author=propose):
    folder.mkdir(parents=True,exist_ok=True)
    starters=starters or env.STARTERS
    path=folder/'state.json'
    cfg=dict(seed=seed,arm=arm,common=common,starters=starters,protocol='paired-v1',rounds=5)
    with (folder/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        state=json.loads(path.read_text()) if path.exists() else dict(config=cfg,members=[],rounds=[],history=[])
        assert state['config']==cfg
        for i in range(len(state['members']),18):
            g,j=divmod(i,3)
            lookup={m['id']:m for m in state['members']}
            old=[lookup[k] for k in state['rounds'][-1]['retained']] if g else []
            mid=f's{i+1:02d}'; tag=f'{arm}/{seed}/{mid}'
            op,parents,skill=author(env,tag,g,j,old) if g else ('initial',[],starters[j])
            tags=[tag+'/a' if g else f'{common}/{seed}/initial/{j}',tag+'/b']
            results=[env.evaluate(key,skill) for key in tags]
            m=member(env,results,tags,mid,skill,op,parents)
            state['members'].append(m)
            for r in range(2):
                # No candidate can enter the team before the second draw.
                batch=state['members'][g*3:i+r]
                team=choose(old+batch) if old or batch else []
                snap=dict(generation=g,slot=j,candidate_id=mid,tag=tags[r],operator=op,parents=parents,
                          draw=r+1,retained=[x['id'] for x in team],merit=merit(team) if team else None,
                          selection_mean=fmean(envelope(team,'selection')) if team else None)
                state['history'].append(snap)
            if j==2:state['rounds'].append(snap)
            write_json(path,state)
            print(arm,seed,f'{2*(i+1)}/36',op,'selection',round(snap['selection_mean'],3),'retained',snap['retained'],flush=True)
        lookup={m['id']:m for m in state['members']}
        docs=[lookup[k] for k in state['rounds'][-1]['retained']]
        assert len(docs)==3
        write_json(folder/'final.json',dict(config=cfg,docs=docs))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('seed',type=int)
    args=parser.parse_args()
    import fair_shared
    train(fair_shared,args.seed,ROOT/'paired'/f'seed-{args.seed}')
