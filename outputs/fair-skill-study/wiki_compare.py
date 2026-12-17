"""Paired fresh program readout for both wiki variants and their controls."""
import argparse
import fcntl
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from statistics import fmean
import json

from assess import ROOT, digest, make_panel, read, write, metrics, interval, FAMILIES
from run_gap import Stage, fresh
from replicate_hybrid import cases_in, fingerprint, lock_json
from run_study import train
from report import count_row

OUT = ROOT / 'wiki-study'
BASE = ('original','native')
WIKIS = ('wiki','wiki-peer')
ARMS = {'original':'fair-skills','native':'fair-skillopt','wiki':'fair-wiki','wiki-peer':'fair-wiki-peer'}
ARMS.update({m:'fair-'+m for m in ('procedure','paired','anchored')})
SCRIPTS = {'wiki':'wiki_train.py','wiki-peer':'wiki_peer.py'}
COHORTS = {
    'test': ((101,102,103),'wiki-csls-fresh-20261212/v1','fair-wiki-test'),
    'repeat': ((201,202,203),'wiki-csls-repeat-20261212/v1','fair-wiki-repeat'),
}

class WikiStage(Stage):
    @property
    def out(self):
        return OUT / self.name

def prepare():
    import fair_shared as shared
    prior = set()
    for p in ROOT.parent.rglob('instances.json'):
        if OUT not in p.parents:
            prior.update(fingerprint(row) for row in cases_in(read(p)))
    for phase,(seeds,salt,namespace) in COHORTS.items():
        panel = make_panel(shared.benchmarks, panel_key=salt)
        for row in panel:
            row['id'] = phase+'-wiki-'+row['id']
        keys = set(map(fingerprint,panel))
        assert len(keys)==120 and not keys.intersection(prior)
        prior.update(keys)
        frozen = dict(seeds=seeds, salt=salt, namespace=namespace, panel_sha=digest(panel),
                      protocol=digest((OUT/'protocol.md').read_text()),training_cases=digest(shared.CASES),
                      candidates=36, drafts=2, repetitions=3)
        lock_json(OUT/phase/'instances.json',panel)
        lock_json(OUT/phase/'plan.json',frozen)

def freeze(stage):
    docs = {m:{} for m in stage.methods}
    for seed in stage.seeds:
        for method in stage.methods:
            root = ROOT / {'native':'skillopt','original':'skills'}.get(method,method) / f'seed-{seed}'
            if method=='native':
                texts = [read(root/f'chain-{i}'/'final.json')['skill'] for i in range(3)]
                assert all(len(read(root/f'chain-{i}'/'history.json'))==12 for i in range(3))
            else:
                final=read(root/'final.json')
                state=read(root/'state.json')
                assert len(state['history'])==36
                assert [r['id'] for r in final['docs']]==state['rounds'][-1]['retained']
                texts=[r['skill'] for r in final['docs']]
            assert len(set(texts))==3 and all(t.strip() for t in texts)
            docs[method][str(seed)] = texts
    plan = read(stage.out/'plan.json')
    frozen = dict(plan=plan,docs=docs,signature=digest([plan,docs]))
    lock_json(stage.out/'frozen.json',frozen)
    return frozen

def test_prefix(stage, method, seed, slot, frozen):
    if method in ('procedure','paired','anchored'):
        texts=frozen['docs']
        skill=texts[method][seed][slot]
        if all(skill!=texts[m][seed][slot] for m in BASE):
            return 'fair-'+method+'-'+stage.name
    return stage.namespace


def costs(stage,bank):
    special=next((x for x in stage.methods if x in ('procedure','paired','anchored')),None)
    prefix='fair-'+(special or 'procedure')+'-'+stage.name
    owners = defaultdict(set)
    charges = defaultdict(Counter)
    for m in stage.methods:
        for rows in bank[m].values():
            for row in rows:
                owners[row['tag']].add(m)
    seen=set()
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        row=json.loads(line)
        p=Path(row['path'])
        if len(p.parts)<4 or p.parts[2] not in {str(s) for s in stage.seeds}:
            continue
        arm=p.parts[1]
        if arm not in {stage.namespace,prefix,'fair-common',*(ARMS[m] for m in stage.methods)}:
            continue
        assert p not in seen
        seen.add(p)
        if arm in (stage.namespace,prefix):
            tag=str(p.parent.parent.parent.relative_to('calls'))
            if tag not in owners:
                continue
            for m in owners[tag]:
                count_row(charges[m+'-test'],row)
            if special is None or arm==prefix:
                count_row(charges['new-physical'],row)
        else:
            for m in stage.methods:
                if arm in ('fair-common',ARMS[m]):
                    count_row(charges[m+'-train'],row)
                    if arm==ARMS[m] and m not in BASE:
                        count_row(charges['new-physical'],row)
                        if p.parts[3]=='wiki':
                            count_row(charges[m+'-compiler'],row)
    for m in stage.methods:
        assert charges[m+'-test']['heuristic']==162
    return charges

def report(stage):
    frozen=freeze(stage)
    raw=read(stage.out/'scores.json')
    panel=read(stage.out/'instances.json')
    assert digest(panel)==raw['panel_hash']==frozen['plan']['panel_sha']
    assert raw['signature']==frozen['signature']
    bank=raw['results']
    by={m:{} for m in stage.methods}
    means={}
    for m in stage.methods:
        for s in stage.seeds:
            rows=bank[m][str(s)]
            for row in rows:
                j,r=row['slot'],row['rep']
                sha=digest(frozen['docs'][m][str(s)][j])
                prefix=test_prefix(stage,m,str(s),j,frozen)
                assert sha==row['skill_sha'] and row['tag']==f"{prefix}/{s}/{j}/{r}/{sha[:24]}"
            summary=metrics(rows,panel)
            scores=summary['per_instance_skill']
            best_by_family=[]
            for f in FAMILIES:
                ix=[i for i,c in enumerate(panel) if c['family']==f]
                best_by_family.append(max(fmean(v[i] for i in ix) for v in scores))
            summary['within_family_gain']=summary['set']-fmean(best_by_family)
            summary['worst_fifth']=fmean(sorted(summary['per_instance_set'])[:24])
            by[m][str(s)]=summary
        means[m]={k:fmean(run[k] for run in by[m].values()) for k in
                  ('set','best_single','gain','within_family_gain','worst_fifth','invalid_case_draws')}
        means[m]['by_family']={f:fmean(run['by_family'][f] for run in by[m].values()) for f in FAMILIES}
    comparisons={}
    promote=[]
    for a in stage.methods:
        for b in stage.methods:
            if a==b or b not in BASE and (a,b)!=('wiki-peer','wiki') or a in BASE and a!='original':
                continue
            delta={s:by[a][s]['set']-by[b][s]['set'] for s in by[a]}
            vec=[fmean(by[a][s]['per_instance_set'][i]-by[b][s]['per_instance_set'][i]
                       for s in by[a]) for i in range(len(panel))]
            comparisons[a+' vs '+b]=dict(delta=fmean(delta.values()),by_seed=delta,
                                            conditional_case_interval=interval(vec,panel))
            if a not in BASE and b in BASE and fmean(delta.values())>0 and sum(v>0 for v in delta.values())>=2:
                if a not in promote:promote.append(a)
    result=dict(means=means,by_seed=by,comparisons=comparisons,qualify=promote,
                costs=costs(stage,bank),panel_sha=digest(panel),signature=frozen['signature'])
    write(stage.out/'results.json',result)
    print(stage.name, means, comparisons, 'qualified',promote,flush=True)
    return result

def run(phase,arms,report_only):
    seeds,salt,namespace=COHORTS[phase]
    stage=WikiStage(phase,seeds,36,3,40,salt,namespace,BASE+tuple(arms))
    if not report_only:
        jobs=[(f'{m}-{s}',[SCRIPTS[m],str(s)]) for m,s in product(reversed(arms),seeds)
              if not (ROOT/m/f'seed-{s}'/'final.json').exists()]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(train,jobs))
        frozen=freeze(stage)
        if not (stage.out/'scores.json').exists():
            fresh(stage,frozen,3)
    return report(stage)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=['register','run','report'])
    mode=cli.parse_args().mode
    with (OUT/'.experiment.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        prepare()
        if mode!='register':
            result=run('test',WIKIS,mode=='report')
            if result['qualify']:
                run('repeat',result['qualify'],mode=='report')
