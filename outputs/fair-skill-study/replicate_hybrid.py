"""Independent seed replication of the fixed native SkillOpt archive selection rule."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from statistics import fmean,stdev
import fcntl
import json

from assess import ROOT, FAMILIES, NSLOTS, REPS, digest, interval, make_panel, metrics, read, score_draw, write
from hybrid_confirm import METHODS, budget
from hybrid_select import select
from run_study import train

SEEDS = (201,202,203)
OUT = ROOT/'replication'
CONF = OUT/'confirmation'
CALL = 'fair-replica-confirm'
SALT = 'fair-archive-independent-replication-20261212/v1'
CASEREP = {'tsp':('coordinates',),'cvrp':('depot','coordinates','demands','capacity'),'bp':('capacity','items')}


def lock_json(path, obj):
    if path.exists():
        if digest(read(path)) != digest(obj):
            raise ValueError(f'Frozen file has changed: {path}')
    else:
        write(path,obj)


def cases_in(saved):
    if isinstance(saved,dict):
        if saved.get('family') in CASEREP:
            yield saved
        else:
            for part in saved.values():
                yield from cases_in(part)
    elif isinstance(saved,list):
        for part in saved:
            yield from cases_in(part)


def fingerprint(case):
    family = case['family']
    return digest([family,*[case[k] for k in CASEREP[family]]])


def panel_and_provenance(shared):
    panel = make_panel(shared.benchmarks,panel_key=SALT)
    for c in panel:
        c['id'] = c['id'].replace('confirm-', 'replica-confirm-', 1)
    ours = {fingerprint(c) for c in panel}
    assert len(ours)==len(panel)==120
    # Enumerate saved instance panels including unrelated past studies. Compare
    # objective-defining input data, ignoring case labels, metadata and seeds.
    checked = {}
    for file in sorted(ROOT.parent.rglob('instances.json')):
        if OUT in file.parents or 'team-replication' in file.parts:
            continue
        rows = list(cases_in(read(file)))
        previous = {fingerprint(c) for c in rows}
        if ours & previous:
            raise ValueError(f'Content overlap with {file}')
        checked[str(file.relative_to(ROOT.parent))] = len(rows)
    assert 'fair-skill-study/hybrid/confirmation/instances.json' in checked
    return panel, checked


def prelock(shared):
    panel,previous = panel_and_provenance(shared)
    plan = dict(training_seeds=SEEDS, panel_salt=SALT, panel_digest=digest(panel),methods=METHODS,
                archive_rule='Start with native winners. At most three one-slot swaps, each improves every view by >= 0.15. Maximize smallest gain, then mean gain, then earlier evaluated.',
                selector_sha256=sha256((ROOT/'hybrid_select.py').read_bytes()).hexdigest(),
                training_panels_sha256=sha256((ROOT/'instances.json').read_bytes()).hexdigest(),
                candidate_opportunities_per_seed=36, inner_drafts=2, slots=3, fresh_repetitions=3,
                cases_per_family=40,
                primary='mean draws per skill and instance, max across three skills, average over cases and then training seeds')
    lock_json(OUT/'protocol.json',plan)
    lock_json(CONF/'instances.json',panel)
    write(OUT/'panel-check.json',dict(panel_sha=digest(panel),unique_cases=120,checked_panels=previous))
    return panel,plan


def train_and_freeze(plan, workers):
    jobs = [(f'replication-native-{s}-{j}', ['native_baseline.py',str(s),str(j)])
            for s,j in product(SEEDS,range(NSLOTS))]
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(train,jobs))
    docs = {m:{} for m in METHODS}
    for s in SEEDS:
        select(s,output_root=OUT)
        chosen = read(OUT/f'seed-{s}'/'final.json')
        for m,key in [('Hybrid','docs'),('SkillOpt','native_docs')]:
            trip = sorted(chosen[key],key=lambda x:x['slot'])
            assert [r['slot'] for r in trip] == list(range(NSLOTS))
            docs[m][str(s)] = [r['skill'] for r in trip]
        assert all(docs['SkillOpt'][str(s)][j] == read(ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json')['skill']
                   for j in range(NSLOTS))
    frozen = dict(plan=plan, docs=docs, signature=digest([plan,docs]))
    lock_json(CONF/'frozen.json',frozen)
    return frozen


def confirm(shared, frozen, panel, workers):
    jobs = []
    for s,j,r,m in product(SEEDS,range(NSLOTS),range(1,REPS+1),METHODS):
        skill = frozen['docs'][m][str(s)][j]
        tag = f'{CALL}/{s}/{j}/{r}/{digest(skill)[:24]}'
        jobs.append((m,s,j,r,skill,tag))
    unique = {tag:skill for _,_,_,_,skill,tag in jobs}
    def generate(item):
        tag,skill = item
        record = shared.evaluate(tag,skill,mode='sequential')
        assert (record['tag'],record['skill'],record['mode'])==(tag,skill,'sequential')
        return tag,record['sources']
    with ThreadPoolExecutor(workers) as pool:
        sources = dict(pool.map(generate,unique.items()))
    # Freeze all freshly generated implementations before scoring the third panel.
    results = defaultdict(lambda:defaultdict(list))
    for m,s,j,r,skill,tag in jobs:
        vec,errors = score_draw(sources[tag],panel,shared,output=CONF)
        results[m][str(s)].append(dict(method=m,seed=s,slot=j,rep=r,tag=tag,skill_sha=digest(skill),
                                      sources=sources[tag],scores=vec,errors=errors))
    write(CONF/'scores.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results=results))


def report():
    raw,frozen,panel = (read(CONF/f) for f in ('scores.json','frozen.json','instances.json'))
    assert digest([read(OUT/'protocol.json'),frozen['docs']])==raw['signature']==frozen['signature']
    assert digest(panel)==raw['panel_hash']==frozen['plan']['panel_digest']
    by = {m:{} for m in METHODS}
    for m,s in product(METHODS,SEEDS):
        sk=str(s)
        rows=raw['results'][m][sk]
        assert all(row['skill_sha']==digest(frozen['docs'][m][sk][row['slot']]) for row in rows)
        by[m][sk]=metrics(rows,panel)
    means={m:{k:fmean(by[m][str(s)][k] for s in SEEDS) for k in ('set','best_single','gain')} for m in METHODS}
    for m in METHODS:
        means[m]['by_family']={f:fmean(by[m][str(s)]['by_family'][f] for s in SEEDS) for f in FAMILIES}
    delta={str(s):by['Hybrid'][str(s)]['set']-by['SkillOpt'][str(s)]['set'] for s in SEEDS}
    per_case=[fmean(by['Hybrid'][str(s)]['per_instance_set'][i]-by['SkillOpt'][str(s)]['per_instance_set'][i] for s in SEEDS) for i in range(len(panel))]
    costs = budget(raw['results'],ROOT/'usage.jsonl',seeds=SEEDS,call=CALL)
    per_seed_costs={str(s):budget({m:{str(s):raw['results'][m][str(s)]} for m in METHODS},
                                   ROOT/'usage.jsonl',seeds=(s,),call=CALL) for s in SEEDS}
    for s in SEEDS:
        n_inner=per_seed_costs[str(s)]['shared-training']['heuristic']
        # Each actually evaluated native text generated two drafts in each of three families.
        n_texts=read(OUT/f'seed-{s}'/'final.json')['archives_evaluated']
        if n_inner != n_texts*6:
            raise ValueError(f'Seed {s}: {n_inner} billed inner calls do not match {n_texts} candidate records')
    result=dict(by_seed=by,means=means,set_delta=fmean(delta.values()),delta_by_seed=delta,
                seed_delta_sd=stdev(delta.values()),conditional_case_interval_95=interval(per_case,panel),
                costs=costs, costs_by_seed=per_seed_costs, shared_training_allocated_to_each_method=costs['shared-training'])
    write(CONF/'results.json',result)
    print('Independent replication set scores',means,'paired deltas',delta,flush=True)
    return result


def main(command,workers):
    import fair_shared as shared
    OUT.mkdir(exist_ok=True)
    with (OUT/'.driver.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if command=='report':
            return report()
        panel,plan=prelock(shared)
        if command=='validate':
            print('Locked 120 independent cases and the selection rule; no model calls.',flush=True)
            return
        frozen=train_and_freeze(plan,workers)
        confirm(shared,frozen,panel,workers)
        return report()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',nargs='?',default='run',choices=('validate','run','report'))
    cli.add_argument('--workers',type=int,default=3,choices=(1,2,3,4))
    args=cli.parse_args()
    main(args.command,args.workers)
