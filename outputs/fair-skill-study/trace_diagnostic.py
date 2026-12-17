"""Can two implementations *of the same skill* provide a stable contrast for a text edit?

Retrospective on old public-to-the-optimizer design/selection scores. No
confirmation scores, candidate code execution, LLM calls, or new training.
"""
from collections import Counter
import itertools
import json
from pathlib import Path
from statistics import fmean, median

ROOT = Path(__file__).resolve().parent
RECORDS = ROOT.parent/'convergence-study'/'records'
FAMILIES = ('tsp', 'cvrp', 'bp')
EPS = 1e-8


def load(path):
    return json.loads(path.read_text())


def direction(delta):
    return 1 if delta > EPS else -1 if delta < -EPS else 0


def comparison(a, b, family):
    n = FAMILIES.index(family)
    x1, x2 = a['design'][n::3], b['design'][n::3]
    y1, y2 = a['selection'][n::3], b['selection'][n::3]
    assert len(x1)==len(x2)==8 and len(y1)==len(y2)==12
    fit = fmean(x2) - fmean(x1)
    target = fmean(y2) - fmean(y1)
    sign = direction(fit)
    return dict(design_diff=fit, selection_diff=target,
                selection_gain_vs_coin=sign*target/2,
                direction=sign*direction(target),
                both_design_valid=all(s > -100 for s in x1+x2))


def collect():
    # These are two independent first drafts of the same text per seed, chosen
    # previously as members of the per-method shortlist. Some starters overlap.
    rows = []
    for p in sorted((RECORDS/'followup-calibration'/'1').glob('*/*.json')):
        seed, key = p.parts[-2], p.stem
        q = RECORDS/'followup-calibration'/'2'/seed/p.name
        a,b = load(p),load(q)
        assert a['skill'] == b['skill'] and a['mode']==b['mode']=='single'
        for f in FAMILIES:
            rows.append(dict(seed=int(seed),skill_key=key,family=f,**comparison(a,b,f)))
    return rows


def summarize(rows):
    if not rows:
        return {}
    buckets = Counter('tied_on_design' if direction(r['design_diff'])==0 else
                      'tied_on_selection' if direction(r['selection_diff'])==0 else
                      'same_order' if r['direction']>0 else 'reversed' for r in rows)
    return dict(pairs=len(rows),**buckets,
                gain_vs_random_program=fmean(r['selection_gain_vs_coin'] for r in rows),
                median_abs_design_diff=median(abs(r['design_diff']) for r in rows))


def independent_skill_probe():
    # For each of the old single-run final text portfolios, compare whether
    # scores of two *different* skills on one/two design searches predict their
    # order after newly generating code on a third search. No audit cost read.
    old = RECORDS.parent
    banks = {k: {s:r['docs'] for s,r in v.items()} for k,v in load(old/'frozen.json').items()}
    banks['SkillOpt-paper'] = {str(s):load(old/'opt-full'/f'seed-{s}'/'frozen.json')['21']['docs']
                               for s in (42,43,44)}
    import hashlib
    docs={}
    for method, seeds in banks.items():
        for seed,ds in seeds.items():
            for x,y in itertools.combinations(ds,2):
                keys=tuple(sorted(hashlib.sha256(d['skill'].encode()).hexdigest()[:24] for d in (x,y)))
                docs[(seed,keys)]=(method,keys)
    outs = []
    evaluable_pairs = 0
    for (seed,keys) in docs:
        records=[]
        for k in keys:
            paths=[RECORDS/'readout'/seed/(k+'.json')]+[
                   RECORDS/'readout-repeat'/str(j)/seed/(k+'.json') for j in (2,3)]
            if not all(p.is_file() for p in paths):
                break
            records.append([load(p) for p in paths])
        if len(records)<2:
            continue
        evaluable_pairs += 1
        for fidx,family in enumerate(FAMILIES):
            for new in range(3):
                rem=[i for i in range(3) if i != new]
                def delta(r,split):
                    return fmean(records[1][r][split][fidx::3])-fmean(records[0][r][split][fidx::3])
                a,b=(delta(r,'design') for r in rem)
                target=delta(new,'selection')
                for label,pred in [('one',direction(a)),('one',direction(b)),('two',direction(a+b))]:
                    # Half weight per each of the two one-draw orders. For a
                    # design tie we emulate a random choice (zero expected gain).
                    outs.append(dict(seed=seed,family=family,draws=label,
                                     weight=0.5 if label=='one' else 1.0,
                                     net_gain=pred*target/2))
    return {'evaluable_seed_text_pairs': evaluable_pairs, **{l:sum(r['weight']*r['net_gain'] for r in outs if r['draws']==l)/
              sum(r['weight'] for r in outs if r['draws']==l) for l in ('one','two')}}


def main():
    pairs=collect()
    result=dict(overall=summarize(pairs),by_family={f:summarize([r for r in pairs if r['family']==f]) for f in FAMILIES},
                valid_design_only=summarize([r for r in pairs if r['both_design_valid']]),
                valid_design_margin_2=summarize([r for r in pairs if r['both_design_valid'] and abs(r['design_diff'])>=2]),
                by_seed={s:summarize([r for r in pairs if r['seed']==s]) for s in (42,43,44)},
                cross_text_fresh_draw=independent_skill_probe(),pairs=pairs)
    path=ROOT/'trace-diagnostic.json'
    path.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='pairs'},indent=2))


if __name__=='__main__':
    main()
