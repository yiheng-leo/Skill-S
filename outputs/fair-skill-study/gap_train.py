"""Train a three-member Skill-S set by targeting measured recoverable design gaps.

python gap_train.py SEED --rounds 3  (resume to 11 for the full budget).
python gap_train.py --diagnose      (existing ordinary training traces only).
"""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
from statistics import fmean

from skills_train import (FAMILIES, ROOT, SYSTEM, choose, design_evidence, envelope,
                          merit, observed_record, write_json)

PROTOCOL = 'recoverable-design-v1'
CAP = 20.
EPS = 1e-9


def read(path):
    return json.loads(path.read_text())


def validity(record, cases):
    """A failed program cannot provide evidence of a recoverable loss."""
    by_family = {
        family: iter(all(score > -100 for score in scores)
                     for scores in zip(*(trial['design'] for trial in record['trials'][family]), strict=True))
        for family in FAMILIES
    }
    return [next(by_family[c['family']]) for c in cases]


def analyze(parents, archive, cases, generation, slot):
    parent_ids = {m['id'] for m in parents}
    coverage = envelope(parents, 'design_both')
    valid = [any(m['valid_both'][i] and abs(m['design_both'][i] - incumbent) <= EPS
                 for m in parents) for i, incumbent in enumerate(coverage)]
    donors = [m for m in archive if m['id'] not in parent_ids]
    improvements = {
        m['id']: [min(CAP, max(0., value - incumbent))
                  if valid[i] and m['valid_both'][i] else 0.
                  for i, (value, incumbent) in enumerate(zip(m['design_both'], coverage, strict=True))]
        for m in donors
    }
    indices = {f:[i for i,c in enumerate(cases) if c['family'] == f] for f in FAMILIES}
    score = {f:fmean(max((gap[i] for gap in improvements.values()), default=0.) for i in idx)
             for f,idx in indices.items()}
    positive = sorted((f for f in FAMILIES if score[f] > EPS), key=score.get, reverse=True)
    if positive:
        focus = positive[1 if slot == 2 and len(positive) > 1 else 0]
        indices_here = indices[focus]
        donor = max(donors, key=lambda m:sum(improvements[m['id']][i] for i in indices_here))
        gaps = improvements[donor['id']]
        winning = sorted((i for i in indices_here if gaps[i] > EPS), key=lambda i:-gaps[i])
        if not winning:
            raise RuntimeError('Positive family opportunity without supporting donor.')
        counter = [i for i in indices_here if valid[i] and donor['valid_both'][i]]
        counter = min(counter, key=lambda i:donor['design_both'][i]-coverage[i])
    else:
        focus = FAMILIES[(generation - 1 + slot) % len(FAMILIES)]
        donor, winning, counter = None, [], None
    return dict(family=focus, opportunities=score, donor=donor['id'] if donor else None,
                top=winning[:2], support=len(winning), counter=counter,
                discarded=len(donors), valid_incumbent=sum(valid))


def probe_moves(donor, parents, cases, focus, folder, seed):
    from action_train import member_probes
    if not focus['top']:
        return []
    family = focus['family']
    maps = {family:[cases[i] for i in focus['top']]}
    rows = {}
    for member in [donor, *parents]:
        rows[member['id']] = {(v['case'],v['step']):v for v in member_probes(member,maps,folder,seed)
                             if v['informative'] and v['valid']}
    matches = []
    for key, v in rows[donor['id']].items():
        if not all(key in rows[p['id']] for p in parents):
            continue
        best_id, best = min(((p['id'],rows[p['id']][key]) for p in parents),
                            key=lambda pair:pair[1]['cost_change'])
        effect = best['cost_change'] - v['cost_change']
        if effect > EPS:
            matches.append((effect, dict(case=v['case'],step=v['step'],observable=v['state'],
                            donor_action=v['chosen_action'],best_incumbent=best_id,
                            incumbent_action=best['chosen_action'],cost_saved=round(effect,6))))
    return [x[1] for x in sorted(matches,key=lambda x:-x[0])[:2]]


def excerpt(source):
    return source if len(source) <= 2800 else source[:1400] + '\n[excerpt omitted]\n' + source[-1400:]


def proposal(generation, slot, parents, archive, cases, info, moves):
    parents = sorted(parents, key=lambda m:m['individual'], reverse=True)
    family = info['family']
    indices = [i for i,c in enumerate(cases) if c['family']==family]
    if slot == 0:
        op, group = 'LS', parents[:1]
        goal = 'Revise the strongest generalist. Preserve its defensible fallback and improve one systematic source of loss. Choose a minimal implementable change. Resolve any ambiguous sign, feasibility requirement, or missing-information fallback.'
    elif slot == 1 or generation % 2:
        op, group = 'CS', parents
        goal = 'Propose an independent decision principle which can beat the existing set on its uncovered design cases. It can share a fallback with its parents, but specify when it chooses a different action. Do not combine every idea into an unimplementable list.'
    else:
        op = 'LS'
        group = [max(parents, key=lambda m:fmean(m['design_both'][i] for i in indices))]
        goal = 'Refine this parent on a difficult region while preserving the moves that already work. Give an operational trigger and a deterministic ranking rule.'
    chunks = [goal, design_evidence(parents,cases)]
    cov = envelope(parents,'design_both')
    donor = next((m for m in archive if m['id'] == info['donor']),None)
    if donor:
        chunks.append(f"Focus: {family}; a discarded skill exceeded the current team on {info['support']} of {len(indices)} design cases. Only cases with two valid drafts contribute to reported opportunities.")
        for i in dict.fromkeys(info['top']+[info['counter']]):
            chunks.append(f"Design {cases[i]['id']} ({cases[i]['group']}): current team {cov[i]:+.2f}; discarded {donor['id']} {donor['design_both'][i]:+.2f}.")
        chunks.append(f"Discarded {donor['id']}: {donor['skill']}\nIts design-selected implementation (case scores above average both drafts):\n{excerpt(donor['sources'][family])}")
        if moves:
            chunks.append("On matched design states a single forced donor action saved this final cost versus the best of the current team at that step, with an identical reference continuation. Units are route length or bin count. These local changes may not explain the full result. Use observable features only; upcoming online arrivals remain unknown.\n"+json.dumps(moves,separators=(',',':')))
        else:
            chunks.append("No locally cheaper donor action was demonstrated on the probed reference paths. Whole-program measurements alone do not identify a cause.")
    else:
        chunks.append(f"No prior discarded skill demonstrates a recoverable design gap. This slot explores {family} by fixed rotation.")
    for m in group:
        errs = '; '.join(e for e in m['errors'][family] if e)
        chunks.append(f"Skill {m['id']}:\n{m['skill']}\nObserved retained implementation for {family}:\n{excerpt(m['sources'][family])}" + ('\nDraft errors: '+errs if errs else ''))
    chunks.append('Use the observed implementations to identify what the agent actually did. Derive your own alternative or refinement, including a concrete comparison an agent can implement and a fallback when that comparison lacks evidence. The generated skill must be usable unchanged by a fresh agent.')
    return op, [m['id'] for m in group], '\n\n'.join(chunks)


def train(seed, env, folder, rounds, inspect_moves=probe_moves):
    if not 1 <= rounds <= 11:
        raise ValueError('Round limit 1–11.')
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path=folder/'state.json'
        config=dict(seed=seed,protocol=PROTOCOL,starters=list(env.STARTERS),opportunity_cap=CAP)
        state=read(path) if path.exists() else dict(config=config,members=[],rounds=[],history=[])
        if state['config']!=config:
            raise ValueError('Checkpoint configuration changed.')
        cases=env.CASES['design']
        for index in range(len(state['history']),3*(rounds+1)):
            generation,slot=divmod(index,3)
            mid=f's{index+1:02d}'
            tag=f'fair-gap/{seed}/{mid}'
            lookup={m['id']:m for m in state['members']}
            parents=[lookup[k] for k in state['rounds'][-1]['retained']] if generation else []
            if generation:
                # All siblings see the same completed-generation archive.
                before=dict.fromkeys(h['candidate_id'] for h in state['history'][:3*generation] if h['candidate_id'])
                archive=[lookup[k] for k in before]
                info=analyze(parents,archive,cases,generation,slot)
                moves=inspect_moves(lookup[info['donor']],parents,cases,info,folder,seed) if info['donor'] else []
                op,pids,prompt=proposal(generation,slot,parents,archive,cases,info,moves)
                write_json(folder/'feedback'/(mid+'.json'),dict(seed=seed,archive=list(before),parents=[p['id'] for p in parents],operator=op,focus=info,moves=moves))
                text=env.llm(tag+'/propose',prompt,system=SYSTEM,temperature=.3,max_tokens=600).strip()
            else:
                tag=f'fair-common/{seed}/initial/{slot}'
                op,pids,text='initial',[],env.STARTERS[slot]
            twin=next((m for m in state['members'] if m['skill']==text),None)
            member=twin
            if text and twin is None:
                record=env.evaluate(tag,text)
                member=observed_record(env,record,tag,text,mid,op,pids)
                member['valid_both']=validity(record,cases)
                state['members'].append(member)
                lookup[mid]=member
            batch=[h['candidate_id'] for h in state['history'][3*generation:] if h['candidate_id']]
            if member:
                batch.append(member['id'])
            chosen=choose(parents,[lookup[k] for k in batch])
            row=dict(generation=generation,slot=slot,candidate_id=member['id'] if member else None,
                     tag=tag,operator=op,parents=pids,duplicate=twin is not None,retained=[m['id'] for m in chosen],
                     merit=merit(chosen),selection_mean=fmean(envelope(chosen,'selection')),design_mean=fmean(envelope(chosen,'design_both')))
            state['history'].append(row)
            if slot==2:
                state['rounds'].append(dict(row))
            write_json(path,state)
            print(f"Recoverable Skill-S seed {seed}: {index+1}/{3*(rounds+1)} {op}, selection {row['selection_mean']:.3f}",flush=True)
        lookup={m['id']:m for m in state['members']}
        for g in sorted({3,11,rounds}.intersection(range(len(state['rounds'])))):
            docs=[dict(lookup[k],slot=i) for i,k in enumerate(state['rounds'][g]['retained'])]
            if len(docs)!=3:
                raise RuntimeError('Three distinct final skills required.')
            result=dict(config=config,rounds=g,slots=3*(g+1),docs=docs)
            write_json(folder/f'r{g}.json',result)
            if g==11:
                write_json(folder/'final.json',result)
        return read(folder/f'r{rounds}.json')


def diagnose():
    """Reconstruct original focus and replay alternative ranking without fitting any candidate."""
    cases=read(ROOT/'instances.json')['design']
    details=[]
    for seed in (101,102,103):
        state=read(ROOT/'skills'/f'seed-{seed}'/'state.json')
        lookup={m['id']:m for m in state['members']}
        for m in lookup.values():
            rec=read(ROOT/'records'/(m['eval_tag']+'.json'))
            m['valid_both']=validity(rec,cases)
        for g,snapshot in enumerate(state['rounds'][:-1],start=1):
            parents=[lookup[k] for k in snapshot['retained']]
            archive=[lookup[k] for k in dict.fromkeys(h['candidate_id'] for h in state['history'][:3*g] if h['candidate_id'])]
            cov=envelope(parents,'design_both')
            means={f:fmean(cov[i] for i,c in enumerate(cases) if c['family']==f) for f in FAMILIES}
            order=sorted(FAMILIES,key=means.get)
            focus=analyze(parents,archive,cases,g,0)
            bp=[v for v,c in zip(cov,cases) if c['family']=='bp']
            details.append(dict(seed=seed,generation=g,raw_mean=means,raw_weakest=order[0],raw_second=order[1],
                                bp_equal_reference=sum(abs(v)<EPS for v in bp),
                                gap=focus,alternative=focus['family'] if focus['donor'] else 'rotate'))
    counts=lambda field:dict(Counter(r[field] for r in details))
    mean_op={f:fmean(r['gap']['opportunities'][f] for r in details) for f in FAMILIES}
    brief=dict(rounds=len(details),old_lowest=counts('raw_weakest'),old_second=counts('raw_second'),
               recoverable_focus=counts('alternative'),average_recoverable=mean_op,
               bp_equal_reference=sum(r['bp_equal_reference'] for r in details),bp_observations=len(details)*28)
    target=ROOT/'recoverable'
    write_json(target/'design-diagnosis.json',dict(summary=brief,rounds=details))
    (target/'design-diagnosis.md').write_text(
        '# Why change which training cases get attention?\n\n'
        f"Bin packing had the lowest average score in {brief['old_lowest'].get('bp',0)} of {len(details)} ordinary training rounds on seeds 101–103. Two proposals per round focused on that family. "
        f"The third proposal focused on TSP in {brief['old_second'].get('tsp',0)} rounds and CVRP in {brief['old_second'].get('cvrp',0)}. "
        f"Across {brief['bp_observations']} repeated round–case observations, the best retained two-draft average on bin packing exactly equaled its best-fit reference {brief['bp_equal_reference']} times. "
        'These are repeated observations of 28 fixed maps.\n\n'
        f"On those same training histories, the new priority would have been CVRP in {brief['recoverable_focus'].get('cvrp',0)} rounds, TSP in {brief['recoverable_focus'].get('tsp',0)}, and bin packing in {brief['recoverable_focus'].get('bp',0)}. The three initial generations had no archived alternative. "
        f"Across all rounds, discarded candidates recovered an average of {mean_op['cvrp']:.2f} score points on CVRP, {mean_op['tsp']:.2f} on TSP, and {mean_op['bp']:.2f} on bin packing under the per-case capped score. "
        'These counts describe a change in available training evidence. A prospective pilot measures whether the revised policy produces better skills.\n')
    return brief


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('seed',type=int,nargs='?')
    cli.add_argument('--rounds',type=int,default=3,choices=range(1,12))
    cli.add_argument('--diagnose',action='store_true')
    args=cli.parse_args()
    if args.diagnose:
        print(json.dumps(diagnose(),indent=2))
    else:
        if args.seed is None:
            cli.error('seed is required to train')
        import action_probe as probe
        if hashlib.sha256((probe.WORK/'wasmtools'/'python312.wasm').read_bytes()).hexdigest()!=probe.SHA256:
            raise RuntimeError('Unexpected WASI worker binary.')
        import fair_shared
        train(args.seed,fair_shared,ROOT/'recoverable'/f'seed-{args.seed}',args.rounds)
