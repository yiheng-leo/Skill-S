"""Pre-registered cold generation trial for evidence-backed worked examples."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
from itertools import product
import json
from pathlib import Path
import re
from statistics import fmean
import subprocess

import action_train as at
import assess
from hybrid_select import canonical
from skills_train import write_json
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'example-skill'
SEEDS=(101,102,103)
FAMILIES=at.FAMILIES
METHODS=('Example','SkillOpt')
STAGES=['initial','fast-1','fast-2','fast-3','fast-4','slow-2','fast-5','fast-6','slow-3']
PLAN=dict(version='example-prefix27-v1',native_stages=STAGES,edit_opportunities=3,cold_evaluations=6,
          choices='one of original and edited per slot; exact 8 teams; per-text mean of initial and fresh selection vectors; 0.75 oracle plus 0.25 strongest single; ties prefer fewer edits then earlier slots',
          training_seeds=SEEDS, panel_key='fair-example-development-20261212/v1',cases_per_family=12,
          readouts_per_slot=2,inner_drafts_per_readout=2,threshold=0.5,required_seed_wins=2,
          instruction='Append one grounded worked example to each prefix parent; preserve its original text. No whole Python program or family-specific scaffold. Both parent and child always get a paired fresh evaluation.')
SYSTEM="""Write ONE short worked example to append to the supplied reusable skill. Use only the observed training evidence. Produce a JSON object with exactly three string fields: 'condition', 'pseudocode', and 'limit'. The pseudocode must be a compact pseudocode decision comparison (up to four short lines) with meaningful comparisons, units, and a deterministic fallback when needed. It must reflect the actual supplied implementation and observable state. The example may name the observed problem. Leave room for transfer to other interfaces. Do not invent data, manufacture successful cases, reproduce a Python function, or use future items or outcomes as inputs. State which action the comparison favors and when its scope ends."""


def rd(p):return json.loads(p.read_text())
def dg(x):return assess.digest(x)
def immutable(p,x):
    if p.exists() and rd(p)!=json.loads(json.dumps(x)):raise RuntimeError('Locked record differs: '+str(p))
    if not p.exists():write_json(p,x)


def prefix(root,seed,slot):
    folder=root/'skillopt'/f'seed-{seed}'/f'chain-{slot}'
    hist=rd(folder/'history.json')[:9]
    if [r['stage'] for r in hist]!=STAGES:raise ValueError('Native 9-stage prefix mismatch.')
    text=(folder/'initial.md').read_text()
    for r in hist[1:]:
        if r['action']!='accept_new_best':
            if r['action'].startswith('accept'):raise ValueError('Unknown native acceptance mode')
            continue
        typ,idx=r['stage'].split('-')
        loc=f'steps/step_{int(idx):04d}' if typ=='fast' else f'slow_update/epoch_{int(idx):02d}'
        text=(folder/'native'/loc/'candidate_skill.md').read_text()
    source=rd(root/'records'/(hist[-1]['tag']+'.json'))
    if canonical(text)!=canonical(source['skill']):raise ValueError('Prefix export and raw record do not match.')
    if list(source['selection'])!=hist[-1]['selection']:raise ValueError('Prefix score mismatch.')
    return {**source,'skill':text,'slot':slot,'prefix_stages':len(hist)}


def eligible_rows(traces):
    return { (r['case'],r['step']):r for r in traces if r['informative'] and r['valid']}


def make_prompt(slot,parents,maps,traces):
    m=parents[slot]
    cases=[c for rows in maps.values() for c in rows]
    own=eligible_rows(traces[slot]);others=[eligible_rows(traces[s]) for s in range(3) if s!=slot]
    candidates=[]
    for k,r in own.items():
        peers=[x[k] for x in others if k in x]
        if len(peers)!=2:continue
        # The advantage is for one action, under the SAME reference suffix.
        advantage=min(z['cost_change'] for z in peers)-r['cost_change']
        case=next(c for c in cases if c['id']==r['case'])
        import action_probe as probe
        # Compare case-normalized cost changes across cost scales.
        candidates.append((round(advantage/max(1e-12,probe.trusted.reference_cost(case)),9),
                           r['outcome']=='helped', r['choice']!=r['reference_choice'],k,r,peers))
    if not candidates:raise ValueError('No comparable design state.')
    best=max(candidates,key=lambda x:x[:3])
    family=best[4]['family']
    subset=[x for x in candidates if x[4]['family']==family and x[3]!=best[3]]
    caution=min(subset,key=lambda x:x[:3]) if subset else best
    def row(x):
        _,_,_,_,r,peers=x
        return dict(family=family,group=r['group'],design_case=r['case'],step=r['step'],
             public_state=r['state'],parent_action=r['chosen_action'],reference_action=r['reference_action'],
             parent_cost_change=r['cost_change'],peer_cost_changes=[z['cost_change'] for z in peers],
             peer_actions=[z['chosen_action'] for z in peers])
    evidence=dict(family=family,most_supported=row(best),least_supported=row(caution),
                  retained_draft=m['selected'][family],
                  draft_design_means=[fmean(t['design']) for t in m['trials'][family]],
                  source_tag=m['tag'],retained_source=m['sources'][family])
    prompt=('Parent skill to keep:\n'+m['skill']+
            '\nThe observed implementation and two contrasting design states follow. Cost change is final cost after forcing this '
            'one action then finishing with a common reference policy, minus the all-reference result (negative is helpful). '
            'These are selected extremes and do not prove a general rule. If differences are zero or the parent loses, '
            'describe the observed behavior accurately rather than claiming an advantage. Extract a small reusable decision example; '
            'do not teach the evaluator or quote its scores in the skill.\n'+json.dumps(evidence,ensure_ascii=False))
    return prompt,evidence


def accept_example(response,parent,source):
    try:
        d=json.loads(response)
    except ValueError:return parent,'invalid JSON'
    if not isinstance(d,dict) or set(d)!={'condition','pseudocode','limit'}:return parent,'invalid fields'
    if not all(isinstance(v,str) and v.strip() for v in d.values()):return parent,'empty field'
    if sum(len(v.split()) for v in d.values())>130 or len(d['pseudocode'].splitlines())>4:return parent,'length limit'
    joined='\n'.join(d.values())
    if re.search(r'(^|\n)\s*(?:async\s+)?(?:def|class|from|import)\s|\x60\x60\x60',joined):return parent,'program instead of example'
    if source.strip() and source.strip() in joined:return parent,'contains entire program'
    return parent.rstrip()+'\n\nWorked example\n'+d['condition'].strip()+'\n'+d['pseudocode'].strip()+'\n'+d['limit'].strip(),'accepted format'


def best_trio(v):
    def score(bits):
        selected=[v[s][choice] for s,choice in enumerate(bits)]
        coverage=fmean(max(x) for x in zip(*selected,strict=True))
        return .75*coverage+.25*max(map(fmean,selected))
    seq=list(product((0,1),repeat=3))
    return max(seq,key=lambda x:(score(x),-sum(x))),{''.join(map(str,k)):score(k) for k in seq}


def fit(seed,h,root=ROOT,dest=OUT,get_probes=at.member_probes):
    folder=dest/f'seed-{seed}';folder.mkdir(parents=True,exist_ok=True)
    with (folder/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if (folder/'final.json').exists():return rd(folder/'final.json')
        pars=[prefix(root,seed,s) for s in range(3)]
        maps=at.panel(h.CASES['design'])
        traces=[get_probes(p,maps,folder,seed) for p in pars]
        alts=[];vecs=[];diags=[]
        for s,p in enumerate(pars):
            prompt,ev=make_prompt(s,pars,maps,traces)
            tag=f'fair-example-edit/{seed}/{s}'
            ans=h.llm(tag+'/propose',prompt,system=SYSTEM,max_tokens=650,temperature=.3)
            t,code=accept_example(ans,p['skill'],ev['retained_source'])
            edit=h.evaluate(tag+'/initial',t,mode='sequential')
            pair=[];metrics=[]
            for base,doc in ((p,p['skill']),(edit,t)):
                coldtag=f'fair-example-cold/{seed}/{s}/1/{dg(doc)[:24]}'
                cold=h.evaluate(coldtag,doc,mode='sequential')
                pair.append([fmean(x) for x in zip(base['selection'],cold['selection'],strict=True)])
                before=eligible_rows(traces[s]);after=eligible_rows(get_probes(cold,maps,folder,seed))
                common=[k for k in before if k in after and before[k]['family']==ev['family']]
                exact=sum(before[k]['choice']==after[k]['choice'] for k in common)
                example_key=(ev['most_supported']['design_case'],ev['most_supported']['step'])
                metrics.append(dict(coldtag=coldtag,retained_record=base['tag'],avg_train=fmean(base['selection']),
                    avg_cold=fmean(cold['selection']),family=ev['family'],program_agreement=[exact,len(common)],
                    example_match=(before[example_key]['choice']==after[example_key]['choice'] if example_key in after else None)))
            immutable(folder/f'edit-{s}.json',dict(original=p['skill'],edited=t,format=code,evidence=ev,diagnostic=metrics))
            alts.append((p['skill'],t));vecs.append(pair);diags.append(metrics)
        choice,merits=best_trio(vecs)
        final=dict(protocol=PLAN['version'],seed=seed,allocation=[27,3,6],choice=list(choice),merits=merits,
                   docs=[dict(slot=s,skill=alts[s][choice[s]]) for s in range(3)],fidelity=diags)
        immutable(folder/'final.json',final)
        return final


def panel_for(h):
    old=assess.NCASES
    try:
        assess.NCASES=PLAN['cases_per_family']
        result=assess.make_panel(h.benchmarks,panel_key=PLAN['panel_key'])
    finally:assess.NCASES=old
    def fp(c):
        return dg({k:v for k,v in c.items() if k not in ('id','size','group','seed')})
    existing={fp(c) for v in h.CASES.values() for c in v}
    for p in (ROOT/'confirmation/instances.json',ROOT/'hybrid/confirmation/instances.json',ROOT/'action-pilot/instances.json'):
        if p.exists():existing.update(fp(c) for c in rd(p))
    if len({fp(c) for c in result})!=36 or any(fp(c) in existing for c in result):raise ValueError('Pilot map collision')
    for c in result:c['id']=c['id'].replace('confirm-','example-dev-',1)
    return result


def freeze(h):
    plan=dict(**PLAN,panel_hash=dg(panel_for(h)),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    immutable(OUT/'protocol.json',plan)
    return plan


def run(h):
    plan=freeze(h)
    with ThreadPoolExecutor(3) as pool:records=list(pool.map(lambda s:fit(s,h),SEEDS))
    texts={m:{} for m in METHODS}
    for s,r in zip(SEEDS,records,strict=True):
        texts['Example'][str(s)]=[x['skill'] for x in r['docs']]
        texts['SkillOpt'][str(s)]=[rd(ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json')['skill'] for j in range(3)]
    immutable(OUT/'frozen.json',dict(plan=plan,docs=texts))
    panel=panel_for(h);immutable(OUT/'instances.json',panel)
    jobs=list(product(METHODS,SEEDS,range(3),(1,2)))
    def draw(job):
        m,s,j,rep=job;t=texts[m][str(s)][j]
        tag=f'fair-example-dev-draw/{s}/{j}/{rep}/{dg(t)[:24]}'
        return h.evaluate(tag,t,mode='sequential')['sources']
    with ThreadPoolExecutor(3) as pool:
        programs=dict(zip(jobs,pool.map(draw,jobs),strict=True))
    scores={m:{} for m in METHODS}
    for m,s in product(METHODS,SEEDS):
        draws=[]
        for j,r in product(range(3),(1,2)):
            vec,errors=assess.score_draw(programs[m,s,j,r],panel,h,output=OUT)
            draws.append(dict(slot=j,rep=r,values=vec,errors=errors))
        avgs=[[fmean(x) for x in zip(*(q['values'] for q in draws if q['slot']==j),strict=True)] for j in range(3)]
        scores[m][str(s)]=dict(oracle=fmean(max(x) for x in zip(*avgs,strict=True)),draws=draws)
    delta=[scores['Example'][str(s)]['oracle']-scores['SkillOpt'][str(s)]['oracle'] for s in SEEDS]
    result=dict(methods=scores,deltas=delta,mean_delta=fmean(delta),promote=fmean(delta)>=.5 and sum(x>0 for x in delta)>=2)
    immutable(OUT/'results.json',result)
    print('Development pilot',delta,fmean(delta),'promote',result['promote'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=('lock','train','pilot'));p.add_argument('seed',type=int,nargs='?')
    opts=p.parse_args();import fair_shared as h
    if opts.mode=='lock':print(freeze(h))
    elif opts.mode=='train':
        if opts.seed not in SEEDS:p.error('Training-only pilot requires seed 101, 102 or 103.')
        freeze(h);fit(opts.seed,h)
    else:run(h)
