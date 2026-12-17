"""Choose two smaller controls from selection data, then score their frozen choices."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
import math
import os
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile
import time

FAMILIES=('tsp','cvrp','bp')
TOL=1e-8


def load(path):
    return json.loads(path.read_text())


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,
                             separators=(',',':')).encode()).hexdigest()


def signed(payload):
    return {**payload,'sha256':digest(payload)}


def write_immutable(path,value):
    if path.exists():
        if load(path)!=value:raise ValueError(f'Changed inputs or results at {path}')
        return
    with NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as fp:
        tmp=Path(fp.name)
        json.dump(value,fp,indent=2,allow_nan=False)
        fp.flush();os.fsync(fp.fileno())
    try:
        try:os.link(tmp,path)
        except FileExistsError:
            if load(path)!=value:raise ValueError(f'Conflicting artifact at {path}')
    finally:tmp.unlink()


def vector(v,n):
    if len(v)!=n or any(x is not None and (type(x) not in (int,float) or not math.isfinite(x)) for x in v):
        raise ValueError('Wrong length or nonfinite saved score')
    return v


def covered(rows):
    return [min((v for v in row if v is not None),default=None) for row in zip(*rows,strict=True)]


def joined(families):
    return [x for f in FAMILIES for x in families[f]]


def ranking(values):
    # Once missing counts tie, summing only valid gaps has the same ordering as a mean.
    return sum(x is None for x in values),math.fsum(x for x in values if x is not None)/len(values)


def select(root):
    """Read only config, final selection history and member records. Commit before scoring."""
    cfg=load(root/'config.json')
    history=load(root/'history.json')
    if len(history)!=cfg['generations']+1 or history[-1]['generation']!=cfg['generations']:
        raise RuntimeError('Final selection has not been recorded yet')
    ids=history[-1]['survivors']
    if len(ids)!=10 or len(set(ids))!=10:raise ValueError('Expected ten unique final skills')
    if len(set(cfg['selection_counts']))!=1:raise ValueError('Pooled ranking assumes balanced selection samples')
    pool={}
    for k in ids:
        rec=load(root/'skills'/k/'member.json')['member']
        if rec['id']!=k:raise ValueError('Mislabeled selection checkpoint')
        pool[k]={f:vector(rec['gaps'][f],n) for f,n in zip(FAMILIES,cfg['selection_counts'],strict=True)}
    assigned={f:min(ids,key=lambda k:ranking(pool[k][f])) for f in FAMILIES}
    def score(trio):
        return ranking(joined({f:covered([pool[k][f] for k in trio]) for f in FAMILIES}))
    trios=list(combinations(ids,3))
    best=min(trios,key=score)
    selected=signed({'version':1,'selection_inputs_sha256':digest([cfg,ids,pool]),
            'source_split':'selection','final_ids':ids,'assigned_by_family':assigned,
            'joint_three':list(best),'triples_considered':len(trios),
            'ordering':'lowest missing count, then lowest summed valid gap divided by case count, then final survivor order'})
    write_immutable(root/'three-controls.json',selected)
    return selected


def metrics(values):
    valid=[x for x in values if x is not None]
    return {'cases':len(values),'eligible':len(valid),'missing':len(values)-len(valid),
            'mean_gap':fmean(valid) if len(valid)==len(values) and valid else None,
            'mean_on_valid_only':fmean(valid) if valid else None}


def compare(ten,other):
    pairs=[(x,y) for x,y in zip(ten,other,strict=True) if x is not None and y is not None]
    tied=sum(math.isclose(x,y,rel_tol=1e-12,abs_tol=TOL) for x,y in pairs)
    won=sum(x<y and not math.isclose(x,y,rel_tol=1e-12,abs_tol=TOL) for x,y in pairs)
    if len(pairs)-tied-won or any(x is None and y is not None for x,y in zip(ten,other)):
        raise ValueError('Nested set monotonicity violated')
    return {'ten_strict_wins':won,'ties':tied,'both_valid':len(pairs),
            'only_ten_valid':sum(x is not None and y is None for x,y in zip(ten,other)),
            'both_missing':sum(x is None and y is None for x,y in zip(ten,other)),
            'mean_gain_pp_on_paired_cases':fmean(y-x for x,y in pairs) if pairs else None}


def score(root):
    path=root/'three-controls.json'
    if not path.is_file():
        raise ValueError('Missing selection-only choices. Run select before opening held-out records.')
    # Recreate choices and check their immutable digest and identity, before opening test records.
    frozen=select(root)
    cfg=load(root/'config.json')
    ids=frozen['final_ids']
    test={}
    raw_digests={}
    for k in ids:
        raw=load(root/'frozen-test'/f'{k}.json')
        if raw['id']!=k:raise ValueError('Mislabeled held-out file')
        raw_digests[k]=digest(raw['replicate_gaps'])
        by_f={}
        for f,n in zip(FAMILIES,cfg['test_counts'],strict=True):
            replicas=raw['replicate_gaps'][f]
            if len(replicas)!=cfg['repeats']:raise ValueError('Missing replicate')
            cols=zip(*(vector(r,n) for r in replicas),strict=True)
            by_f[f]=[fmean(c) if all(v is not None for v in c) else None for c in cols]
            if by_f[f]!=raw['test_gaps'][f]:raise ValueError(f'Replicate mean mismatch: {k}/{f}')
        test[k]=by_f
    systems={
        'one_per_family':{f:test[frozen['assigned_by_family'][f]][f] for f in FAMILIES},
        'joint_three':{f:covered([test[k][f] for k in frozen['joint_three']]) for f in FAMILIES},
        'ten':{f:covered([test[k][f] for k in ids]) for f in FAMILIES},
    }
    for profile in systems.values():profile['all']=joined(profile)
    summary={name:{f:metrics(v) for f,v in profile.items()} for name,profile in systems.items()}
    effects={name:{f:compare(systems['ten'][f],v) for f,v in systems[name].items()}
             for name in ('one_per_family','joint_three')}
    results=signed({'version':1,'selection_sha256':frozen['sha256'],
               'frozen_test_inputs_sha256':digest(raw_digests),'test_metrics':summary,'ten_vs':effects,
               'instance_gaps':systems,'tie_abs_tolerance_pp':TOL,
               'interpretation':'Nested best-per-instance comparisons. The ten may always use the same member as either control. Any extra gain measures coverage within this already trained set.'})
    write_immutable(root/'three-controls-test.json',results)
    return results


def watch(root):
    cfg=load(root/'config.json')
    until=cfg['generations']+1
    while not (root/'history.json').exists() or len(load(root/'history.json'))<until:
        time.sleep(0.25)
    return select(root)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('select','score','watch'))
    parser.add_argument('run_dir',type=Path)
    args=parser.parse_args();root=args.run_dir.resolve()
    record={'select':select,'score':score,'watch':watch}[args.action](root)
    print(args.action,record['sha256'],root,flush=True)
