"""Skill-S CS/LS pilot with causal one-action probes on reference design paths.

python action_train.py SEED --rounds 3. The same SEED can resume to --rounds 11.
All model calls and the frozen skill evaluator match primary Skill-S, except
the outer proposer also observes action consequences on 12 design instances.
"""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
from statistics import fmean
import subprocess

import action_probe as probe
from skills_train import (FAMILIES, ROOT, SYSTEM, choose, envelope, merit,
                          observed_record, operator_prompt, write_json)

PROTOCOL='design-action-v1'


def read(p):return json.loads(p.read_text())


def sig(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()


def panel(design):
    groups={}
    for case in design:
        lst=groups.setdefault((case['family'],case['group']),[])
        if len(lst)<2:lst.append(case)
    result={f:[c for (family,g),rows in groups.items() if family==f for c in rows] for f in FAMILIES}
    if any(len(rows)!=4 for rows in result.values()):
        raise ValueError('Expected two groups x two design maps in each family.')
    return result


def observed_state(case,predictions):
    """Construct features strictly from runtime function arguments; use labels separately."""
    f=case['family']
    rows=[]
    def record(*args):
        ref_output=probe.trusted.REFERENCES[f](*args)
        idx=len(rows)
        val=predictions[idx]
        if f=='bp':
            item,bins=args
            options=set(bins)
            ref=min(bins)
            informative=len(options)>1
            before=dict(item=item,available_capacity_levels=sorted(options))
            def action(v):return dict(available_space=v,residual=v-item)
        else:
            cur,depot,feasible=args[:3]
            d=args[-1]
            ref=ref_output
            options=set(feasible)
            informative=len(options)>1
            before=dict(remaining_feasible=len(feasible),at_depot=cur==depot)
            if f=='cvrp':
                before['capacity_left']=args[3]
                if cur!=depot:options.add(depot)
            def action(v):
                row=dict(distance_now=round(d[cur][v],4),distance_to_depot=round(d[v][depot],4),
                         is_depot=v==depot)
                if f=='cvrp':row['demand']=0 if v==depot else args[4][v]
                return row
        valid=type(val) is int and val in options
        info=dict(case=case['id'],group=case['group'],family=f,step=idx,
                  informative=informative,valid=valid,reference_choice=ref,choice=val if valid else None)
        if informative and valid:
            different=val!=ref
            effect=probe.forcing_result(case,idx,val) if different else 0.0
            outcome=('reference' if not different else 'helped' if effect < -1e-8
                     else 'hurt' if effect>1e-8 else 'unchanged')
            info.update(state=before,reference_action=action(ref),chosen_action=action(val),
                        cost_change=round(effect,7),outcome=outcome)
        rows.append(info)
        return ref_output
    probe.trusted.objective(case,record)
    if len(rows)!=len(predictions):raise ValueError('Probe and reference step counts differ.')
    return rows


def member_probes(member,maps,folder,seed):
    source_digest=sig([member['sources'],maps,PROTOCOL])
    store=folder/'probes';store.mkdir(exist_ok=True)
    p=store/(source_digest+'.json')
    with probe._lock_file(store/(source_digest+'.lock')):
        if p.is_file():
            data=read(p)
            if data['seed']!=seed or data['signature']!=source_digest:raise ValueError('Action probe cache mismatch.')
            return data['rows']
        rows=[]
        for f,cases in maps.items():
            try:
                arrays=probe.replay(member['sources'][f],cases)
            except (subprocess.TimeoutExpired,RuntimeError):
                # A timeout or worker response too large for this bounded
                # diagnostic contributes no usable action evidence.
                arrays=[[None]*len(probe.reference_states(c)) for c in cases]
            with probe._lock_file(ROOT/'locks'/'cpu'):
                for case,pred in zip(cases,arrays,strict=True):
                    rows.extend(observed_state(case,pred))
        write_json(p,dict(seed=seed,signature=source_digest,rows=rows))
        return rows


def augment(generation,slot,op,parent_ids,all_probes):
    # One contrasting state per family and outcome. Rotate groups by generation
    # and slot; if no such state exists in that group, use the other group.
    output=[]
    for f in FAMILIES:
        state_choices={}
        counted=Counter()
        for mid,data in all_probes.items():
            for row in data:
                if row['family']!=f or not row['informative']:continue
                counted[row.get('outcome','invalid')]+=1
                if row['valid']:
                    state_choices.setdefault((row['case'],row['step']),{})[mid]=row
        groups=sorted({r['group'] for rows in state_choices.values() for r in rows.values()})
        preferred=groups[(generation+slot)%len(groups)] if groups else None
        exemplars=[]
        for outcome in ('helped','hurt','unchanged'):
            scored=[]
            for state_id,decisions in state_choices.items():
                for mid,row in decisions.items():
                    if row['outcome']!=outcome:continue
                    # For LS prefer own parent; CS favors actual differences
                    # between teammates at this precise state.
                    others=[(k,v) for k,v in decisions.items() if k!=mid and v['choice']!=row['choice']]
                    priority=(mid in parent_ids if op=='LS' else bool(others),
                              row['group']==preferred,bool(others),abs(row['cost_change']))
                    scored.append((priority,mid,row,others))
            if not scored:continue
            _,mid,row,others=max(scored,key=lambda z:z[0])
            example=dict(case=row['case'],group=row['group'],step=row['step'],state=row['state'],
                         reference_action=row['reference_action'],skill=mid,chosen=row['chosen_action'],
                         effect=outcome,cost_change=row['cost_change'])
            if others:
                # Describe actual alternatives in the *same* state.
                k,v=min(others,key=lambda t:t[1]['cost_change'])
                example['teammate']=dict(skill=k,chosen=v['chosen_action'],cost_change=v['cost_change'])
            exemplars.append(example)
        output.append(dict(family=f,units='bins' if f=='bp' else 'route length',
                           outcome_counts=dict(counted),examples=exemplars))
    note=('\n\nMatched design decisions: every program was queried on the same prefix made by the reference. '
          'Cost change = final cost after substituting just its chosen action and then following the reference for the rest, minus reference final cost. '
          'Negative is helpful. An unchanged move is a different action with the same final cost. Counts include all observed decisions, '
          'examples deliberately include helped, hurt and unchanged deviations when present. These measurements use a fixed reference continuation, '
          'not the candidate policy. Use only observable state information when writing a transferable decision. '
          'The agent cannot observe upcoming online arrivals or future outcomes. Examples do not establish which single feature caused a change. '
          'Identify an observable condition that distinguishes a useful deviation from a harmful or unnecessary one when the evidence supports it.\n')
    return note+json.dumps(output,separators=(',',':')),output


def train(seed,env,folder,rounds,get_probes=member_probes):
    if not 1<=rounds<=11:raise ValueError('Round limit must lie between 1 and 11.')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with (folder/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        maps=panel(env.CASES['design'])
        config=dict(seed=seed,protocol=PROTOCOL,starters=list(env.STARTERS),panel=sig(maps))
        path=folder/'state.json'
        state=read(path) if path.is_file() else dict(config=config,members=[],history=[],rounds=[])
        if state['config']!=config:raise ValueError('Cannot mix different configurations.')
        prior_probes={}
        for index in range(len(state['history']),3*(rounds+1)):
            generation,slot=divmod(index,3)
            by_id={m['id']:m for m in state['members']}
            old=[by_id[k] for k in state['rounds'][-1]['retained']] if generation else []
            mid=f's{index+1:02d}';tag=f'fair-action/{seed}/{mid}'
            if generation:
                op,parents,prompt=operator_prompt(generation,slot,old,env.CASES['design'])
                for m in old:
                    if m['id'] not in prior_probes:prior_probes[m['id']]=get_probes(m,maps,folder,seed)
                addition,summary=augment(generation,slot,op,parents,{m['id']:prior_probes[m['id']] for m in old})
                write_json(folder/'feedback'/(mid+'.json'),dict(seed=seed,generation=generation,parents=parents,observations=summary))
                text=env.llm(tag+'/propose',prompt+addition,system=SYSTEM,temperature=.3,max_tokens=600).strip()
            else:
                tag=f'fair-common/{seed}/initial/{slot}'
                op,parents,text='initial',[],env.STARTERS[slot]
            twin=next((m for m in state['members'] if m['skill']==text),None)
            if text and twin is None:
                res=env.evaluate(tag,text)
                member=observed_record(env,res,tag,text,mid,op,parents)
                state['members'].append(member);by_id[mid]=member
            else:
                member=twin
            batch=[r['candidate_id'] for r in state['history'][generation*3:] if r['candidate_id']]
            if member:batch.append(member['id'])
            chosen=choose(old,[by_id[k] for k in batch])
            rec=dict(generation=generation,slot=slot,candidate_id=member['id'] if member else None,tag=tag,
                     operator=op,parents=parents,duplicate=twin is not None,retained=[m['id'] for m in chosen],
                     merit=merit(chosen),selection_mean=fmean(envelope(chosen,'selection')),
                     design_mean=fmean(envelope(chosen,'design_both')))
            state['history'].append(rec)
            if slot==2:state['rounds'].append(dict(rec))
            write_json(path,state)
            print(f'Action Skill-S {seed} {index+1}/{3*(rounds+1)} {op}, selection {rec["selection_mean"]:.3f}',flush=True)
        for g in sorted({rounds,3,11}.intersection(range(len(state['rounds'])))):
            snapshot=state['rounds'][g]
            members={m['id']:m for m in state['members']}
            output=dict(config=config,rounds=g,slots=(g+1)*3,docs=[members[k] for k in snapshot['retained']])
            write_json(folder/f'r{g}.json',output)
            if g==11:write_json(folder/'final.json',output)
        return read(folder/f'r{rounds}.json')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('seed',type=int)
    p.add_argument('--rounds',type=int,choices=range(1,12),default=3)
    args=p.parse_args()
    if hashlib.sha256((probe.WORK/'wasmtools'/'python312.wasm').read_bytes()).hexdigest()!=probe.SHA256:
        raise RuntimeError('Unexpected worker binary.')
    import fair_shared
    train(args.seed,fair_shared,ROOT/'action'/f'seed-{args.seed}',args.rounds)
