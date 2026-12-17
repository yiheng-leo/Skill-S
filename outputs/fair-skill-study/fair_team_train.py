"""Train a native SkillOpt-based set, one conditional skill at a time.

Three native chains, twelve opportunities each. The anchor uses original
SkillOpt. Later chains preserve the upstream text optimizer but evaluate a
candidate in the context of the frozen earlier skills. Only design examples
are used for optimizer reflection. Selection scores gate text changes.
"""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
from statistics import fmean
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
PROTOCOL='native-complementary-gate-v1'
FAMILIES=('tsp','cvrp','bp')


def read(path):
    return json.loads(path.read_text())


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=1))
    tmp.replace(path)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def max_case(records,split):
    return [max(row) for row in zip(*(r[split] for r in records),strict=True)]


def joint(own,covered):
    return .75*max(own,covered)+.25*own


def merit(record,teammates,split='selection'):
    if not teammates:
        return fmean(record[split])
    return fmean(joint(x,y) for x,y in zip(record[split],max_case(teammates,split),strict=True))


def next_slot(starters,occupied,team):
    options=[s for s in range(3) if s not in occupied]
    if not team:
        return max(options,key=lambda s:fmean(starters[s]['selection']))
    cover=max_case(team,'selection')
    def gain(s):
        return fmean(max(0,x-c) for x,c in zip(starters[s]['selection'],cover,strict=True))
    return max(options,key=gain)


def replay(root=ROOT):
    summaries=[]
    for seed in (101,102,103):
        native=root/'skillopt'/f'seed-{seed}'
        chains=[read(native/f'chain-{s}'/'history.json') for s in range(3)]
        starters=[read(root/'records'/(ch[0]['tag']+'.json')) for ch in chains]
        base=[read(native/f'chain-{s}'/'final.json') for s in range(3)]
        frozen=[];order=[];stages=[]
        for position in range(3):
            s=next_slot(starters,order,frozen)
            order.append(s)
            if not position:
                frozen.append(base[s]);continue
            replayed=starters[s]
            for last,row in zip(chains[s],chains[s][1:]):
                if not row['proposed_tag']:continue
                p=read(root/'records'/(row['proposed_tag']+'.json'))
                original=read(root/'records'/(last['tag']+'.json'))
                # Paired comparison holds the original predecessor fixed. A
                # separate replay also lets prior conditional choices accumulate.
                raw=fmean(p['selection'])-fmean(original['selection'])
                cond=merit(p,frozen)-merit(original,frozen)
                alternative=merit(p,frozen)-merit(replayed,frozen)
                stages.append(dict(slot=s,stage=row['stage'],raw_delta=raw,conditional_delta=cond,
                                   raw_accept=raw>1e-10,matched_conditional_accept=cond>1e-10,
                                   actual_action=row['action'],replayed_accept=alternative>1e-10))
                if alternative>1e-10:replayed=p
            frozen.append(replayed)
        summaries.append(dict(seed=seed,order=order,evaluated=len(stages),changed=sum(
            r['raw_accept']!=r['matched_conditional_accept'] for r in stages),
            native_set=fmean(max_case(base,'selection')),fixed_archive_conditional_set=fmean(max_case(frozen,'selection')),
            stages=stages))
    data=dict(protocol=PROTOCOL,measures='Matched stage decisions and sequential fixed-proposal replay; only selection rows read.',
              seeds=summaries)
    write(root/'team-native'/'development-replay.json',data)
    for r in summaries:
        print({k:v for k,v in r.items() if k!='stages'})
    return data


def arm_tag(tag):
    return tag.replace('fair-skillopt/','fair-teamopt/',1) if tag.startswith('fair-skillopt/') else tag


def direct_adapter(native,harness,seed,slot,folder,teammates):
    class TeamHarness:
        FAMILIES=harness.FAMILIES
        CASES=harness.CASES
        def llm(self,tag,*a,**kw):
            return harness.llm(arm_tag(tag),*a,**kw)

    class Conditional(native.RoutingAndPacking):
        def rollout(self,env,skill,out_dir,**kwargs):
            out=Path(out_dir)
            name=out.parent.name
            if name.startswith('step_'):self.step='fast-'+str(int(name[5:]))
            elif name.startswith('epoch_'):self.step='slow-'+str(int(name[6:]))
            split=env[0]['split']
            rec=self.lookup(skill)
            if rec is None:
                if split!='selection':
                    raise RuntimeError('Conditional reflection requires an evaluated skill.')
                tag=(f'fair-common/{seed}/initial/{slot}' if self.step=='initial'
                     else f'fair-teamopt/{seed}/chain-{slot}/{self.step}')
                rec=harness.evaluate(tag,skill,mode='sequential')
                if rec['tag']!=tag or rec['skill']!=skill:raise ValueError('Candidate evaluation mismatch.')
                native.save(folder/'members'/(native.digest(skill)+'.json'),rec)
            # Native trace carries unchanged code, scores and iteration numbers.
            rows=super().rollout(env,skill,out_dir,**kwargs)
            covered=max_case(teammates,split)
            wins=sum(rec[split][x['index']]>covered[x['index']]+1e-9 for x in env)
            losses=sum(rec[split][x['index']]<covered[x['index']]-1e-9 for x in env)
            ties=len(env)-wins-losses
            for item,row in zip(env,rows,strict=True):
                i=item['index']
                own=rec[split][i]; prior=covered[i];value=joint(own,prior)
                soft=(value+100)/10000
                if not 0<=soft<=1:raise ValueError('Joint value outside affine score range.')
                row.update(raw_score=own,teammate_score=prior,own_minus_team=own-prior,
                           marginal_coverage=max(0.,own-prior),conditional_score=value,soft=soft)
                if split=='design':
                    row['hard']=int(own>prior+1e-9)
                    if row['hard']:
                        row.pop('fail_reason',None)
                    elif own==-100:
                        row['fail_reason']='Invalid submitted heuristic on this instance.'
                    else:
                        row['fail_reason']='Frozen teammates match or exceed this skill on this instance.'
                    trace_path=out/'predictions'/item['id']/'conversation.json'
                    trace=read(trace_path)
                    for tr,t in zip(trace,rec['trials'][item['task_type']],strict=True):
                        x=t['design'][i//3]
                        tr['env_feedback']+=(f' The best frozen teammate scored {prior:+.4f}. '
                            f'This draft minus that teammate: {x-prior:+.4f}; '
                            f'conditional score: {joint(x,prior):+.4f} (75% best member on this case + 25% this draft). '
                            f'Across this batch the retained program beat teammates on {wins}, matched on {ties}, and trailed on {losses} of {len(env)} cases. '
                            'Seek gains where the existing skills need help while preserving individual performance.')
                    native.save(trace_path,trace)
            native.save(out/'adapter-results.json',rows)
            return rows
    return Conditional(TeamHarness(),seed,slot,folder)


def train(seed,harness,root=ROOT):
    import native_baseline as native
    out=root/'team-native'/f'seed-{seed}'
    out.mkdir(parents=True,exist_ok=True)
    with (out/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if (out/'final.json').exists():return read(out/'final.json')
        starters=[harness.evaluate(f'fair-common/{seed}/initial/{s}',text,mode='sequential')
                  for s,text in enumerate(harness.STARTERS)]
        frozen=[];order=[];orig={}
        for position in range(3):
            s=next_slot(starters,order,frozen)
            folder=out/f'chain-{s}'
            folder.mkdir(exist_ok=True)
            ancestry=dict(protocol=PROTOCOL,slot=s,seed=seed,position=position,predecessors=list(order),
                          actual_teammates=[{'slot':k,'tag':r['tag'],'skill':r['skill'],'signature':digest([r['skill'],r['design'],r['selection']])}
                                            for k,r in zip(order,frozen,strict=True)],
                          slot_starter=harness.STARTERS[s],original_starting_mean=fmean(starters[s]['selection']))
            f=folder/'ancestry.json'
            if f.is_file() and read(f)!=ancestry:raise ValueError('Resuming under different teammates.')
            write(f,ancestry)
            if not position:
                # No conditioning changes apply to the first chain. Identical
                # source, config, model calls and outputs; account its full use.
                path=root/'skillopt'/f'seed-{seed}'/f'chain-{s}'
                if not (path/'final.json').is_file():raise RuntimeError('Original anchor chain required: '+str(path))
                if read(path/'history.json')[0]['tag']!=starters[s]['tag']:raise ValueError('Mismatched anchor.')
                write(folder/'reuse.json',dict(source=str(path),count_training_budget=True))
                write(folder/'history.json',read(path/'history.json'))
                write(folder/'final.json',read(path/'final.json'))
            else:
                adapter=direct_adapter(native,harness,seed,s,folder,frozen)
                # Reuse the complete native run and native best_skill.md export.
                # Only adapter construction changes inside this one process.
                with patch.object(native,'RoutingAndPacking',return_value=adapter):
                    native.run(harness,seed,s,harness.STARTERS[s],folder)
            rec=read(folder/'final.json')
            if len(read(folder/'history.json'))!=12:raise RuntimeError('Incomplete native chain.')
            frozen.append(rec);order.append(s);orig[s]=rec
        final=dict(protocol=PROTOCOL,seed=seed,opportunities=36,order=order,
                   docs=[dict(slot=s,skill=orig[s]['skill'],tag=orig[s]['tag']) for s in range(3)])
        write(out/'final.json',final)
        return final


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('seed',nargs='?',type=int)
    p.add_argument('--replay',action='store_true')
    a=p.parse_args()
    if a.replay:replay()
    elif a.seed is None:p.error('Use SEED or --replay.')
    else:
        import fair_shared
        train(a.seed,fair_shared)
