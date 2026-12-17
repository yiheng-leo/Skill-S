"""Recompute held-out metrics from cached raw lengths; never call a model."""
from pathlib import Path
from hashlib import sha256
from statistics import mean
import json
import math
import sys

ROOT=Path(__file__).resolve().parent
sys.path.append(str(ROOT.parents[1] / 'src'))
from skill_s.evaluation import reference_cost
def load(path):return json.loads(path.read_text())
def digest(o):return sha256(json.dumps(o,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
CASES=load(ROOT/'instances.json')['audit']
REF=[reference_cost(case) for case in CASES]
def close(x,y):
    assert math.isclose(x,y,abs_tol=1e-9,rel_tol=1e-12),(x,y)
def costs(source,family):
    filtered=[c for c in CASES if c['family']==family]
    p=ROOT/'scores'/(digest([source,'audit',family,filtered])+'.json')
    return [r.get('cost') for r in load(p)['raw']]
def check_metrics(d, members):
    assert len(members)==3 and all(len(v)==72 for v in members)
    expected=[max(v[i] for v in members) for i in range(72)]
    for x,y in zip(expected,d['per_case'],strict=True):close(x,y)
    for m,n in zip(members,d['members'],strict=True):
        for x,y in zip(m,n,strict=True):close(x,y)
    close(mean(expected),d['mean'])
    close(max(mean(m) for m in members),d['best_single'])
    close(d['mean']-d['best_single'],d['complement'])
    close(mean(sorted(expected)[:15]),d['weakest'])
    for fam in range(3):close(mean(expected[fam::3]),d['family'][fam])
def sources_to_scores(sources):
    raw_by_family={f:costs(src,f) for f,src in sources.items()}
    raw=[raw_by_family[c['family']][i//3] for i,c in enumerate(CASES)]
    return raw,[100*(r/v-1) if v is not None else -100 for r,v in zip(REF,raw,strict=True)]
def label(doc):
    return sha256(doc['skill'].encode()).hexdigest()[:24]
def records(doc,seed):
    h=label(doc)
    tags=[f'readout/{seed}/{h}',f'readout-repeat/2/{seed}/{h}',f'readout-repeat/3/{seed}/{h}']
    for tag in tags:
        rec=load(ROOT/'records'/(tag+'.json'))
        assert rec['skill']==doc['skill']
        yield rec['sources']
def check_repeated(path,docs):
    d=load(path);seed=d['seed']
    means=[];cost_rows=[];score_rows=[]
    for j,doc in enumerate(docs):
        independent=[sources_to_scores(src) for src in records(doc,seed)]
        raw=[a for a,b in independent];scores=[b for a,b in independent]
        for xs,ys in zip(scores,d['raw'][j],strict=True):
            for x,y in zip(xs,ys,strict=True):close(x,y)
        cost_rows.append(raw);score_rows.append(scores)
        means.append([mean(v[i] for v in scores) for i in range(72)])
    check_metrics(d['metrics'],means)
    for j in range(3):
        observed=mean(max(m[j][i] for m in score_rows) for i in range(72))
        close(observed,d['oracle_separately_per_draw'][j])
    return means,cost_rows,score_rows
def example(seed,docs,means,cost_rows,score_rows):
    overall=max(range(3),key=lambda j:mean(means[j]))
    for i,case in enumerate(CASES):
        if case['family']=='bp':continue
        win=max(range(3),key=lambda j:means[j][i])
        values=[cost_rows[k][r][i] for k in (overall,win) for r in range(3)]
        if None in values:continue
        if means[win][i]<=means[overall][i]+1 or not all(cost_rows[win][r][i]<cost_rows[overall][r][i] for r in range(3)):continue
        bank=load(ROOT/'skills'/f'{seed}-sequential.json')
        ids=[]
        for doc in docs:
            ids.append(next(m['id'].upper() for m in bank['candidates'] if m['skill']==doc['skill'] and m['sources']==doc['sources']))
        reverse=next((j for j in range(72) if CASES[j]['family']==case['family'] and means[overall][j]>means[win][j]+1 and all(cost_rows[k][r][j] is not None for k in (overall,win) for r in range(3))),None)
        return dict(seed=seed,case=case['id'],family=case['family'],group=case['group'],size=len(case['coordinates'])-(case['family']=='cvrp'),best=ids[overall],helper=ids[win],
            raw_lengths=[values[:3],values[3:]],case_scores=[means[overall][i],means[win][i]],single_means=[mean(means[overall]),mean(means[win])],reference=REF[i],
            best_doc=docs[overall]['skill'],helper_doc=docs[win]['skill'],
            other_case=None if reverse is None else [CASES[reverse]['id'],means[overall][reverse],means[win][reverse]])
def run():
    frozen=load(ROOT/'frozen.json')
    frozen['Skill-S-rich']={seed:{'docs':docs} for seed,docs in load(ROOT/'rich-freeze.json').items()}
    for method,bank in load(ROOT/'archive-freeze.json').items():frozen[method+'-archive']=bank
    for budget,title in [('21','SkillOpt-paper'),('27','SkillOpt-paper-27')]:
        frozen[title]={str(seed):load(ROOT/'opt-full'/f'seed-{seed}'/'frozen.json')[budget] for seed in (42,43,44)}
    checked=[];illustrations=[]
    for m,bank in frozen.items():
        for seed,record in bank.items():
            docs=record['docs']
            p=ROOT/'readout'/f'{m.replace(" ","-")}-{seed}.json'
            if p.is_file():
                output=load(p)
                for view in ('frozen','fresh'):
                    sources=[d['sources'] for d in docs] if view=='frozen' else [next(records(d,seed)) for d in docs]
                    check_metrics(output[view],[sources_to_scores(src)[1] for src in sources])
                checked.append(p.name+' frozen,fresh')
            p=ROOT/'repeated'/f'{m}-{seed}.json'
            if p.exists():
                means,raw,ss=check_repeated(p,docs)
                checked.append(p.name+' repeated')
                if m=='Skill-S':
                    ill=example(seed,docs,means,raw,ss)
                    if ill:illustrations.append(ill)
    report={'verified':checked,'illustration':illustrations[0] if illustrations else None}
    (ROOT/'qa-readout.json').write_text(json.dumps(report,ensure_ascii=False,indent=1))
    print('Verified',len(checked),'comparisons. Example',report['illustration'])

if __name__=='__main__':run()
