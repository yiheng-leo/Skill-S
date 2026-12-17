"""Secondary matched allocation: 24 text slots + 12 independent re-evaluations.

Usage: python stability_arm.py SEED skills  (or skillopt). The native arm
requires a complete native chain history for each slot. Only the first eight
stage positions can enter the shortlist. No confirmation data are read here.
"""
import argparse
import fcntl
import hashlib
from itertools import combinations
import json
from pathlib import Path
from statistics import fmean

from skills_train import envelope, observed_record, write_json

ROOT=Path(__file__).resolve().parent
NMAIN=24
NSHORT=6
PROTOCOL='prefix24-plus12-v1'


def read(path):
    return json.loads(path.read_text())


def key(text):
    return hashlib.sha256(text.encode()).hexdigest()


def candidates(seed,method,env,root):
    if method=='skills':
        state=read(root/'skills'/f'seed-{seed}'/'state.json')
        prefix=state['history'][:NMAIN]
        if len(prefix)!=NMAIN:
            raise ValueError('Skill-S has not yet finished the first 24 positions.')
        index={m['id']:m for m in state['members']}
        archive=[index[r['candidate_id']] for r in prefix if r['candidate_id']]
    elif method=='skillopt':
        chains=[read(root/'skillopt'/f'seed-{seed}'/f'chain-{slot}'/'history.json') for slot in range(3)]
        expected=['initial','fast-1','fast-2','fast-3','fast-4','slow-2','fast-5','fast-6']
        for chain in chains:
            if [p['stage'] for p in chain[:8]]!=expected:
                raise ValueError('Missing or misordered native training stages.')
        seen=set()
        archive=[]
        for stage in range(8):
            for chain in chains:
                row=chain[stage]
                tag=row['tag'] if stage==0 else row['proposed_tag']
                if not tag or tag in seen:
                    continue
                seen.add(tag)
                rec=read(root/'records'/(tag+'.json'))
                archive.append(observed_record(env,rec,tag,rec['skill'],tag,row['stage'],[]))
    else:
        raise ValueError(method)
    # Exact duplicate texts use the earliest result, never the higher score.
    seen={}
    for member in archive:
        seen.setdefault(key(member['skill']),member)
    return list(seen.values())


def shortlist(pool):
    ranked=sorted(pool,key=lambda m:m['individual'],reverse=True)
    chosen=ranked[:3]
    remaining=ranked[3:]
    while len(chosen)<NSHORT:
        def gain(m):
            trial=chosen+[m]
            return (fmean(envelope(trial,'design_both'))+fmean(envelope(trial,'selection')))/2
        winner=max(remaining,key=gain)
        remaining.remove(winner)
        chosen.append(winner)
    return chosen


def choose_trio(rows):
    def score(trio):
        coverage=fmean(envelope(trio,'selection_mean_three'))
        anchor=max(fmean(x['selection_mean_three']) for x in trio)
        return .75*coverage+.25*anchor
    return list(max(combinations(rows,3),key=score))


def run(seed,method,env,root=ROOT):
    folder=root/'stability'/method/f'seed-{seed}'
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'.run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        pool=candidates(seed,method,env,root)
        if len(pool) < NSHORT:
            status = dict(protocol=PROTOCOL, seed=seed, method=method, prefix_slots=NMAIN,
                          unique_prefix_texts=len(pool), refit_evaluations=0,
                          reason='Fewer than six distinct evaluated skills in the prefix.')
            write_json(folder/'ineligible.json',status)
            raise ValueError(f'{method} {seed}: {len(pool)} unique texts, need {NSHORT}.')
        six=shortlist(pool)
        pre=dict(protocol=PROTOCOL,seed=seed,method=method,prefix_slots=NMAIN,
                 unique_prefix_texts=len(pool),shortlisted=[{'skill':m['skill'],'original_tag':m['eval_tag']} for m in six])
        frozen=folder/'shortlist.json'
        if frozen.is_file() and read(frozen)!=pre:
            raise ValueError('Previously locked shortlist differs from prefix calculation.')
        if not frozen.exists():
            write_json(frozen,pre)
        if (folder/'final.json').is_file():
            return read(folder/'final.json')
        rows=[]
        for slot,m in enumerate(six):
            skill=m['skill']
            tags=[m['eval_tag']]
            draws=[m['selection']]
            for rep in (1,2):
                tag=f'fair-refit/{seed}/{slot}/{rep}/{key(skill)}'
                result=env.evaluate(tag,skill)
                if result['skill']!=skill or result['tag']!=tag or len(result['selection'])!=len(draws[0]):
                    raise ValueError('Re-evaluation text, tag, or panel differs.')
                tags.append(tag)
                draws.append(result['selection'])
            rows.append(dict(slot=slot,skill=skill,skill_sha=key(skill),draw_tags=tags,
                             selection_draws=draws,selection_mean_three=[fmean(x) for x in zip(*draws,strict=True)]))
        trio=choose_trio(rows)
        selection=fmean(envelope(trio,'selection_mean_three'))
        anchor=max(fmean(m['selection_mean_three']) for m in trio)
        final=dict(**pre,refit_evaluations=NSHORT*2,docs=trio,
                   selection=selection,anchor=anchor,merit=.75*selection+.25*anchor)
        write_json(folder/'six-evaluations.json',rows)
        write_json(folder/'final.json',final)
        print(f'Frozen {method} {seed}, mean selection {selection:+.3f}, strongest single {anchor:+.3f}',flush=True)
        return final


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('seed',type=int)
    p.add_argument('method',choices=['skills','skillopt'])
    opts=p.parse_args()
    import fair_shared
    run(opts.seed,opts.method,fair_shared)
