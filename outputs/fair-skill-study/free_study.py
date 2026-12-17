"""Free-document arm. Uses the same two locked panels. No intervention in trained text."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import json,hashlib,argparse
from assess import read,write,ROOT,digest,metrics,FAMILIES
from run_study import train as launch
from run_gap import Stage
from assess import score_draw
from replicate_hybrid import lock_json
from paired_train import observations, train
from skills_train import envelope
import fair_shared as env

OUT=ROOT/'free-study'
ARM='fair-free'
SYSTEM="""Write one self-contained general skill for a fresh agent designing deterministic constructive heuristics. You may change the entire algorithm, representation, workflow, or use of memory inside a single decision. The parents are starting points. Use any precise English instructions, mathematical comparisons or pseudocode that you expect to reproduce well under the supplied interface. Keep one coherent strategy, no preset sections by problem. No scores, case identifiers, training history or teammate references in the output. The future agent will only receive your skill and the relevant task. Return the full standalone skill text directly."""
class SharedStart:
    CASES=env.CASES
    @staticmethod
    def evaluate(tag,skill):
        if tag.startswith(ARM+'/') and tag.split('/')[2] in ('s01','s02','s03'):
            assert tag.endswith('/b')
            tag=tag.replace(ARM+'/','fair-neutral-skills/',1)
        return env.evaluate(tag,skill)
def author(_,tag,g,j,old):
    order=sorted(old,key=lambda m:-m['individual'])
    op='LS' if j==0 or (j==2 and g%2==0) else 'CS'
    p=order[0] if j!=2 or op=='CS' else order[1+g//2%2]
    parents=[p] if op=='LS' else order
    if op=='LS':
        query='Local search. Preserve the useful policy of '+p['id']+' and make one targeted change. '
        if max(p['noise'].values())>5:query+='First find decisions being lost in translation. Clarify the intended action or simplify that part.'
        else:query+='Test a specific change in the way actions are compared. Explain how the implementer can preserve the underlying principle.'
    else:
        query='Complementary search. Create a different mechanism that can plausibly outperform the set where it still makes costly decisions. '
        query+=('Focus on differences in consequences of actions.' if j==1 else 'Focus on the impact of incomplete observations or limited resources.')
    cases=env.CASES['design'];base=envelope(old,'robust_d')
    info=[query,'Scores are relative to a fixed reference, zero is parity, -100 is failure. For each case the robust score uses 75% mean and 25% lower of two independent implementations.']
    for m in order:info.append(m['id']+'\n'+m['skill']+'\n'+observations(m))
    for f in FAMILIES:
        ix=[i for i,c in enumerate(cases) if c['family']==f]
        info.append(f'{f}, mean best robust score {fmean(base[i] for i in ix):+.2f}. Hard cases:')
        for i in sorted(ix,key=base.__getitem__)[:4]:
            info.append(cases[i]['group']+' '+', '.join(f"{m['id']} {m['robust_d'][i]:.1f}" for m in order))
    focus=max(p['noise'],key=p['noise'].get)
    if op=='LS':info.append('Independent retained implementations exhibiting the most disagreement for this parent, '+focus+'\n'+'\n'.join(x[:2050] for x in p['examples'][focus]))
    info+=['The available task interfaces are:', *env.evaluation.TASKS.values(), env.evaluation.CONTRACT,'Return the new standalone text only.']
    proposal=env.llm(tag+'/propose','\n\n'.join(info),system=SYSTEM,temperature=.45,max_tokens=1150,
                    seed=int(env.digest(tag.replace(ARM+'/','fair-neutral-skills/',1)+'/propose')[:7],16)).strip()
    return op,[m['id'] for m in parents],proposal or p['skill']
def job(s):
    train(SharedStart,s,ROOT/'free'/f'seed-{s}',arm=ARM,common='fair-neutral-common',
          starters=read(ROOT/'neutral-study'/'common.json'),author=author)
class FStage(Stage):
    @property
    def out(self):return OUT/self.name
def prepare(b):
    s=FStage('cohort-'+str(b),tuple(range(b,b+3)),36,3,40,'','fair-neutral-readout',('free',))
    origin=ROOT/'neutral-study'/s.name
    panel=read(origin/'instances.json')
    base=read(origin/'plan.json')
    assert digest(panel)==base['panel_sha'] and base['seeds']==list(s.seeds)
    plan=dict(base=base,panel_sha=digest(panel),protocol=digest((OUT/'plan.md').read_text()),
        sha={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in ('free_study.py','paired_train.py','fair_shared.py','neutral-study/locked.json')})
    lock_json(s.out/'plan.json',plan)
    lock_json(s.out/'panel.json',panel)
    return s,plan
def fresh(s,frozen,workers):
    panel=read(s.out/'panel.json')
    assert digest(panel)==frozen['plan']['panel_sha']
    def deploy(args):
        k,j,r=args
        text=frozen['docs']['free'][str(k)][j]
        tag=f'{s.namespace}/{k}/{j}/{r}/{digest(text)[:24]}'
        data=env.evaluate(tag,text)
        assert data['skill']==text and data['tag']==tag
        src=data['sources']
        scores,errors=score_draw(src,panel,env,output=ROOT/'neutral-study'/s.name)
        return dict(method='free',seed=k,slot=j,rep=r,skill_sha=digest(text),
                    tag=tag,scores=scores,errors=errors,sources=src)
    results={str(k):[] for k in s.seeds}
    jobs=[(k,j,r) for k in s.seeds for j in range(3) for r in range(1,4)]
    with ThreadPoolExecutor(workers) as pool:
        for row in pool.map(deploy,jobs):results[str(row['seed'])].append(row)
    write(s.out/'scores.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results={'free':results}))

def run(b):
    s,plan=prepare(b)
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(launch,[(f'free-{k}',['free_study.py','train','--seed',str(k)]) for k in s.seeds]))
    docs={'free':{}}
    for seed in s.seeds:
        path=ROOT/'free'/f'seed-{seed}'
        final,state=read(path/'final.json'),read(path/'state.json')
        assert len(state['history'])==36 and len(state['members'])==18
        assert [m['skill'] for m in state['members'][:3]]==read(ROOT/'neutral-study'/'common.json')
        assert [m['id'] for m in final['docs']]==state['rounds'][-1]['retained']
        docs['free'][str(seed)]=[m['skill'] for m in final['docs']]
    frozen=dict(plan=plan,docs=docs,signature=digest([plan,docs]))
    lock_json(s.out/'frozen.json',frozen)
    if not (s.out/'scores.json').exists():fresh(s,frozen,2)
    raw=read(s.out/'scores.json')
    panel=read(s.out/'panel.json')
    assert raw['signature']==frozen['signature'] and raw['panel_hash']==digest(panel)
    by={}
    for seed,rows in raw['results']['free'].items():
        t=metrics(rows,panel); best=[]
        for f in FAMILIES:
            ix=[i for i,c in enumerate(panel) if c['family']==f]
            best.append(max(fmean(v[i] for i in ix) for v in t['per_instance_skill']))
        t['within_family_gain']=t['set']-fmean(best)
        t['worst_fifth']=fmean(sorted(t['per_instance_set'])[:24]);by[seed]=t
    av={k:fmean(r[k] for r in by.values()) for k in ('set','best_single','gain','within_family_gain','worst_fifth','invalid_case_draws')}
    av['by_family']={f:fmean(r['by_family'][f] for r in by.values()) for f in FAMILIES}
    write(s.out/'results.json',dict(by_seed={'free':by},means={'free':av},panel_sha=digest(panel),signature=frozen['signature']))
    print(b,av,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','train','run']);p.add_argument('--seed',type=int);a=p.parse_args()
    if a.mode=='train':job(a.seed)
    else:
        for b in (301,401):prepare(b)
        if a.mode=='run':
            for b in (301,401):run(b)
