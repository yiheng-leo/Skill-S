"""Prospective case check of archived implementations. No training or new calls."""
from retain_code import HERE,ROOT,check,read,env,digest,METHODS,LABELS
from pathlib import Path
from datetime import datetime
from statistics import fmean,stdev
from collections import defaultdict
import hashlib,math,json,sys
from assess import make_panel
OUT=HERE/'deployment'
SETTINGS=dict(name='frozen-implementation selection, 2026-12-13, exploratory',key='select-predeploy-20261213-0532-v1',
  questions='32 per family, first 32 generated per family, 8 per size x distribution. Shared across all 6 training seeds.',
  comparisons='average of three before the max vs choose one of three per skill on 28 design cases. Secondary policy selects one skill on 12 selection cases after design picks a program.',
  rules='Fewest failures on design, then highest mean, then first. For skill lookup use average selection performance, ties by first. All failures kept. Methods identical rules.',
  scope='New instances only. Same generation model, programs, training seeds as completed main comparison. Post-hoc idea, not independent training evidence.')
FAMS=('tsp','cvrp','bp')
def fingerprint(r):
    return digest({k:v for k,v in r.items() if k in ('family','coordinates','items','demands','capacity')})
def load():
    arms=defaultdict(dict)
    avoid=set()
    for items in env.CASES.values():avoid.update(fingerprint(v) for v in items)
    for block in [301,401]:
        for m in METHODS:
            p=ROOT/('free-study' if m=='free' else 'neutral-study')/f'cohort-{block}'
            docs=read(p/'frozen.json')['docs'][m]
            oldpanel=read(p/('panel.json' if m=='free' else 'instances.json'))
            avoid.update(fingerprint(v) for v in oldpanel)
            # Read only source identity, never test scores.
            for seed,texts in docs.items():
                banks=[]
                for j,doc in enumerate(texts):
                    copies=[]
                    for r in (1,2,3):
                        f=ROOT/'records'/f'fair-neutral-readout/{seed}/{j}/{r}/{digest(doc)[:24]}.json'
                        rec=read(f)
                        assert rec['skill']==doc and rec['tag']==str(f.relative_to(ROOT/'records').with_suffix(''))
                        copies.append(rec)
                    banks.append(copies)
                arms[m][seed]=banks
    allcases=make_panel(env.benchmarks,panel_key=SETTINGS['key'])
    cases={f:[r for r in allcases if r['family']==f][:32] for f in FAMS}
    keys={fingerprint(v) for fam in cases.values() for v in fam}
    assert len(keys)==96 and not keys.intersection(avoid)
    for vals in cases.values():
        count=defaultdict(int)
        for v in vals:count[v['group'],v['size']]+=1
        assert len(count)==4 and set(count.values())=={8}
    return arms,cases
def prepare():
    OUT.mkdir(exist_ok=True)
    arms,cases=load()
    mapping={}
    for m in METHODS:
        assert len(arms[m])==6
        mapping[m]={}
        for seed,banks in arms[m].items():
            mapping[m][seed]={}
            for index,f in enumerate(FAMS):
                picks=[];strength=[]
                for versions in banks:
                    grades=[v['design'][index::3] for v in versions]
                    assert all(len(g)==28 for g in grades)
                    k=max(range(3),key=lambda i:(-grades[i].count(-100),fmean(grades[i])))
                    picks.append(k)
                    valid=versions[k]['selection'][index::3]
                    assert len(valid)==12
                    strength.append(fmean(valid))
                mapping[m][seed][f]={'program':picks,'skill':strength.index(max(strength)),
                  'sources':[[digest(v['sources'][f]) for v in versions] for versions in banks]}
    info=dict(settings=SETTINGS,program_map=mapping,panels=cases,
        script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),main_hash=digest(read(ROOT/'neutral-study/locked.json')))
    p=OUT/'locked.json'
    if p.exists():
        assert read(p)['plan']==info
    else:
        with p.open('x') as fp:json.dump(dict(plan=info,time=datetime.now().isoformat(),digest=digest(info)),fp)
    print('Locked',digest(info),'programs',len({(k,digest(src)) for group in arms.values() for banks in group.values() for versions in banks for z in versions for k,src in z['sources'].items()}),flush=True)
    return arms,cases,mapping
def run():
    check()
    arms,cases,mapping=prepare()
    path=OUT/'cache.jsonl'
    cache={r['sha']:r for r in map(json.loads,path.read_text().splitlines())} if path.exists() else {}
    def score(f,src):
        key=digest([cases[f],src])
        if key not in cache:
            results=[]
            for j in range(0,32,8):
                check();batch=cases[f][j:j+8]
                answers=env.execute(src,batch) if src.strip() else [{'error':'missing source'}]*8
                for c,v in zip(batch,answers,strict=True):
                    results.append(dict(score=100*(env.evaluation.reference_cost(c)/v['cost']-1) if 'cost' in v else -100.,
                         error=v.get('error','')[:120]))
            cache[key]=dict(sha=key,rows=results,family=f)
            with path.open('a') as fp:fp.write(json.dumps(cache[key])+'\n')
            if len(cache)%50==0:print(len(cache),flush=True)
        return [t['score'] for t in cache[key]['rows']]
    def measure(v):
        return fmean(max(c) for c in zip(*v,strict=True))
    result={}
    for m,group in arms.items():
        result[m]={}
        for s,banks in group.items():
            by={}
            for f in FAMS:
                all_scores=[[score(f,r['sources'][f]) for r in vs] for vs in banks]
                a=[[fmean(z) for z in zip(*t,strict=True)] for t in all_scores]
                choice=mapping[m][s][f]
                chosen=[v[i] for v,i in zip(all_scores,choice['program'],strict=True)]
                by[f]=dict(average=measure(a),choose=measure(chosen),early=fmean(chosen[choice['skill']]),
                      average_within=measure(a)-max(map(fmean,a)),choose_within=measure(chosen)-max(map(fmean,chosen)),
                      failed=sum(z.count(-100) for z in chosen))
            result[m][s]=dict(by=by,means={k:fmean(q[k] for q in by.values()) for k in by['tsp']})
    (OUT/'results.json').write_text(json.dumps(result,indent=1))
    print('Complete',len(cache))
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='run':run()
    else:raise ValueError

