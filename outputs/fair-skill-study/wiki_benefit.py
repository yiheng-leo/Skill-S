"""Independent offline audit of frozen panels. No evaluator imports, no model calls.

Run python3 wiki_benefit.py to audit all scored wiki-study stages.
Use --stdout and explicit stage directories to review a subset without writing.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import tempfile

for thread_var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS',
                   'MKL_NUM_THREADS', 'BLIS_NUM_THREADS'):
    os.environ[thread_var] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parent / 'wiki-study'
FAMILIES = ('tsp', 'cvrp', 'bp')
SEPARATE_ARMS = ('procedure', 'paired', 'anchored')
NAMES = ('set', 'best_single', 'gain', 'within_family_gain', 'worst_fifth',
         *FAMILIES, 'cross_draw_score', 'cross_draw_best_single_score',
         'cross_draw_gain', 'cross_draw_within_family_gain',
         'tsp_gain', 'cvrp_gain', 'bp_gain')
TOL = 1e-10
NOTES = [
    "All differences are method minus full SkillOpt in score points. Higher scores are better. Zero is the simple heuristic reference.",
    "Set = average the three code draws per skill and case, choose the best of three skills per case, then average cases within seed. This uses observed outcomes, not a learned router.",
    "Best single = strongest fixed skill by mean over the whole panel within a seed. Gain = set minus best single. A weak single skill can inflate gain.",
    "Within-family gain = set minus using a different strongest fixed skill per problem. The three family gains are also shown separately.",
    "Worst fifth = mean of the 24 lowest case scores of each set separately. Different sets can have different worst cases.",
    "Cross-draw = for each of three held-out draws, choose a skill by averaging the other two draws on the same cases, and score it on the omitted draw. Compare against choosing a single skill globally or per problem on these same two draws. Ties split evenly.",
    "Cross-draw agreement counts only cases with all nine scores valid. Unique rate requires unique winners on both sides. Tie-aware rate is the chance a random tied prediction is among held-out best skills. Folds overlap. This tests resampling of code on the same cases, not routing to new cases.",
    "Invalid code scores stay at -100 in all performance estimates. Validity and agreement counts are descriptive. Count totals across seeds are seed-case observations, not distinct maps.",
    "clean_sensitivity restricts both arms to the same complete seed-case observations (all 18 scores valid). These conditional pooled means exclude failures and are diagnostic only. Never substitute them for the primary estimate.",
    "repeat_sensitivity asks whether a second skill repeatedly helps within a family. On draw 1 alone, pick the unique highest-mean fixed skill on the OTHER 39 cases of that family. Nominate a different skill only if it uniquely wins the omitted case. Ambiguous ties do not count.",
    "Keep that nomination fixed. A strict repeat requires the nominee to beat the fixed skill again on BOTH draws 2 and 3. Also report whether it uniquely beats all three on both draws. Rates use all eligible cases or all nominations as labeled. No nominations gives a null conditional rate.",
    "held_out_gain averages draw 2 and 3 score differences over ALL nominations, including reversals. gain_per_case applies the nomination only where made, assigning zero change elsewhere. Neither measure can be used to pick a skill on a completely new case.",
    "Penalized diagnostic keeps failures at -100. The paired all-valid sensitivity compares the two sets on the same cases with all 18 scores valid. Both use the original draw 1 family decisions. Code is reused over cases, so counts are descriptive, not independent trials.",
    "Paired crossed bootstrap resamples training seeds and cases independently. Cases are sampled within each of 12 family/group/size strata. Each resample uses identical indices across methods and the same case panel across seeds. Fixed-skill choices and worst fifth are recomputed.",
    "Intervals are 2.5 and 97.5 percentiles conditional on the observed code draws and fixed strata. Three training seeds give limited resolution. They do not adjust for choosing arms to repeat or comparing many arms. Panels and controls reused across stages are not independent evidence."
]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def digest(item):
    raw = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def close(a, b, label):
    check(np.allclose(a, b, rtol=0, atol=TOL), f'Inconsistent saved {label}')


def check_tag(plan, stage, docs, method, seed, slot, prefix):
    if method in SEPARATE_ARMS:
        check(stage.name in ('test', 'repeat') and stage.parent.name == method,
              f'Unrecognized result location for {method}')
        shared = any(docs[method][seed][slot] == docs[other][seed][slot]
                     for other in ('original','native') if other in docs)
        expected = plan['namespace'] if shared else f'fair-{method}-{stage.name}'
    elif method in ('native','original','wiki','wiki-peer'):
        expected = plan['namespace']
    else:
        return
    check(prefix == expected, f'{method}/{seed}/{slot} expected namespace {expected}, got {prefix}')


def load(stage, tracking):
    """Verify identity and pairing independently of the shared evaluator."""
    panel, locked, raw = [read(stage / (name + '.json'))
                          for name in ('instances', 'frozen', 'scores')]
    published = read(stage/'results.json') if (stage/'results.json').is_file() else {}
    plan, docs = locked['plan'], locked['docs']
    wiki = (stage/'plan.json').is_file()
    if wiki:
        check(plan == read(stage/'plan.json'), 'Frozen plan changed')
        check((plan['drafts'], plan['repetitions']) == (2, 3), 'Unexpected inner budget')
    ph = digest(panel)
    check(ph == raw['panel_hash'] == plan.get('panel_sha', plan.get('panel_digest', ph))
          == published.get('panel_sha', ph), 'Inconsistent case panel')
    sig = digest([plan, docs])
    check(sig == locked['signature'] == raw['signature'] == published.get('signature', sig),
          'Inconsistent frozen signature')
    seeds = [str(s) for s in plan.get('seeds', plan.get('training_seeds', []))]
    check(len(seeds) == len(set(seeds)) == 3, 'Expected three seeds')
    ids = [c['id'] for c in panel]
    check(len(panel) == len(set(ids)) == 120, 'Expected 120 distinct case IDs')
    check([c['family'] for c in panel] == [f for f in FAMILIES for _ in range(40)],
          'Unexpected case order or count')
    strata = defaultdict(list)
    fingerprints = set()
    for i, c in enumerate(panel):
        strata[c['family'], c['group'], c['size']].append(i)
        fp = digest({k:v for k,v in c.items() if k not in ('id', 'group', 'size', 'seed')})
        fingerprints.add(fp)
        check(tracking['cases'].setdefault(fp, ph) == ph, 'Different panels share maps')
    check(len(fingerprints) == 120 and len(strata) == 12 and
          all(len(v)==10 for v in strata.values()), 'Unbalanced or repeated cases')
    bank = raw['results']
    native = 'native' if 'native' in bank else 'SkillOpt'
    check(native in bank and set(bank) == set(docs) == set(published.get('by_seed', bank)),
          'Methods missing or different')
    if wiki and stage.parent.name in SEPARATE_ARMS:
        check({'original','native',stage.parent.name} <= set(bank),
              f'Missing control or experimental arm in {stage}')
    methods = [native, *sorted(set(bank) - {native})]
    data = np.empty((len(methods), len(seeds), 3, 3, 120))
    for a, m in enumerate(methods):
        check(set(seeds) == set(bank[m]) == set(docs[m]) == set(published.get('by_seed', bank)[m]),
              'Unpaired seeds')
        for b, s in enumerate(seeds):
            rows, texts = bank[m][s], docs[m][s]
            label = f'{stage.name}/{m}/{s}'
            check(len(texts) == len(set(texts)) == 3 and all(t.strip() for t in texts),
                  f'{label} missing or duplicate text')
            check(len(rows) == 9 and {(row['slot'],row['rep']) for row in rows}
                  == {(j,r) for j in range(3) for r in range(1,4)}, f'{label} incomplete draw grid')
            for row in rows:
                j, r = row['slot'], row['rep']
                sha = digest(texts[j])
                prefix = row['tag'].split('/')[0]
                check(row['method']==m and str(row['seed'])==s and sha==row['skill_sha']
                      and row['tag']==f'{prefix}/{s}/{j}/{r}/{sha[:24]}'
                      and set(row['sources'])==set(FAMILIES), f'{label} draw identity mismatch')
                if wiki:
                    check_tag(plan,stage,docs,m,s,j,prefix)
                sigrow = digest([row['sources'],row['scores'],row['errors']])
                check(tracking['tags'].setdefault(row['tag'],sigrow)==sigrow,
                      f'{label} reused tag produced different results')
                if m in (native, 'original'):
                    identity = (ph, m, s, j, r)
                    check(tracking['controls'].setdefault(identity, row['tag']) == row['tag'],
                          f'{label} control draws changed between arms')
                vector = np.array(row['scores'], dtype=float)
                check(vector.shape==(120,) and np.isfinite(vector).all() and vector.min()>=-100.,
                      f'{label} invalid score vector')
                failures = [ids[i] for i in np.flatnonzero(vector == -100)]
                check(sorted(failures) == sorted(e['case'] for e in row['errors']),
                      f'{label} invalid scores do not match error log')
                data[a,b,j,r-1] = vector
            if not published:
                continue
            actual = data[a,b].mean(axis=1)
            saved = published['by_seed'][m][s]
            close(actual, saved['per_instance_skill'], label+' skill scores')
            close(actual.max(axis=0), saved['per_instance_set'], label+' case scores')
            close((data[a,b]==-100).sum(), saved['invalid_case_draws'], label+' invalid count')
    return data, methods, seeds, np.array(list(strata.values())), published, ph, sig


def winners(x, axis):
    return np.abs(x - x.max(axis=axis, keepdims=True)) <= TOL


def held_out(data):
    """Shape (method, seed, skill, omitted draw, case)."""
    select = np.stack([(data[..., (r+1)%3, :] + data[..., (r+2)%3, :]) / 2
                       for r in range(3)], axis=3)
    pick = winners(select, 2)
    held = winners(data, 2)
    selected = (data*pick).sum(axis=2) / pick.sum(axis=2)
    valid = data > -100
    complete = valid.all(axis=(2,3))
    usable = np.broadcast_to(complete[:,:,None,:], selected.shape)
    unique = usable & (held.sum(axis=2)==1) & (pick.sum(axis=2)==1)
    overlap = (held & pick).sum(axis=2)
    counts = dict(valid_case_draws=valid.sum(axis=(2,3,4)), total_case_draws=np.full(data.shape[:2],1080),
                  complete_cases=complete.sum(axis=-1), cases=np.full(data.shape[:2],120),
                  cases_with_a_fully_valid_skill=valid.all(axis=3).any(axis=2).sum(axis=-1),
                  unique_matches=(unique*overlap).sum(axis=(2,3)), unique_pairs=unique.sum(axis=(2,3)),
                  tie_aware_matches=(usable*overlap/pick.sum(axis=2)).sum(axis=(2,3)),
                  valid_pairs=usable.sum(axis=(2,3)))
    return selected.mean(axis=2), counts


def stats(best, held_score, global_means, family_means):
    """Arrays include optional resampling dimension before method and seed."""
    by_family = best.reshape(*best.shape[:-1], 3, 40).mean(axis=-1)
    family_gain = by_family - family_means.mean(axis=-2).max(axis=-2)
    score = best.mean(axis=-1)
    single = global_means.mean(axis=-1).max(axis=-1)
    worst = np.partition(best, 23, axis=-1)[...,:24].mean(axis=-1)

    def cv(values):
        # values are slot/draw or slot/draw/family averages over the sampled cases
        axis = score.ndim
        other = (values.sum(axis=axis+1, keepdims=True) - values) / 2
        pick = winners(other, axis)
        return ((values*pick).sum(axis=axis) / pick.sum(axis=axis)).mean(
            axis=tuple(range(axis, values.ndim-1)))
    cv_one, cv_fam = cv(global_means), cv(family_means)
    return np.stack([score, single, score-single, family_gain.mean(axis=-1), worst,
                     *np.moveaxis(by_family,-1,0), held_score, cv_one,
                     held_score-cv_one, held_score-cv_fam,
                     *np.moveaxis(family_gain,-1,0)],axis=-1)


def estimates(data, strata, draws, seed):
    rng = np.random.default_rng(seed)
    M,S = data.shape[:2]
    best = data.mean(axis=3).max(axis=2)
    held, counts = held_out(data)
    point = stats(best, held.mean(axis=-1), data.mean(axis=-1),
                  data.reshape(M,S,3,3,3,40).mean(axis=-1))
    samples = np.empty((draws,M,len(NAMES)))
    for pos in range(0, draws, 128):
        L = min(128, draws-pos)
        sample = rng.integers(0, 10, size=(L,12,10))
        ix = strata[np.arange(12)[None,:,None],sample].reshape(L,120)
        weight = np.zeros((L,120), dtype=int)
        np.add.at(weight, (np.arange(L)[:,None],ix), 1)
        # All seeds see the same weighted case panel, paired across methods.
        groups = np.einsum('msjrfk,bfk->bmsjrf',data.reshape(M,S,3,3,3,40),
                           weight.reshape(L,3,40), optimize=False) / 40.
        res = stats(np.take(best, ix, axis=-1).transpose(2,0,1,3),
                    np.einsum('msi,bi->bms',held,weight)/120., groups.mean(axis=-1),groups)
        si = rng.integers(S,size=(L,S))
        sampled = np.take_along_axis(res, si[:,None,:,None],axis=2)
        samples[pos:pos+L] = sampled.mean(axis=2)
    return point, samples, counts


def metrics(vector):
    return dict(zip(NAMES, vector.tolist()))


def check_summary(item, vector, desc):
    for name in ('set','gain','best_single','within_family_gain','worst_fifth'):
        if name in item:
            close(item[name], vector[NAMES.index(name)], desc+' '+name)
    for family in FAMILIES:
        close(item['by_family'][family], vector[NAMES.index(family)], desc+' '+family)


def summarize_counts(counts):
    result = {k:v.item() for k,v in counts.items()}
    for name, num, den in [('unique_agreement','unique_matches','unique_pairs'),
                           ('tie_aware_agreement','tie_aware_matches','valid_pairs')]:
        result[name] = result[num]/result[den] if result[den] else None
    return result


def clean_sensitivity(data, idx, seeds):
    pair = data[[0,idx]]
    complete = (pair > -100.).all(axis=(0,2,3))
    score = pair.mean(axis=3).max(axis=2)
    held, _ = held_out(pair)
    def restricted(mask):
        v = dict(cases=int(mask.sum()))
        if mask.any():
            for key, x in [('set', score),('cross_draw_score',held)]:
                baseline, arm = x[:,mask].mean(axis=1)
                v[key] = dict(baseline=float(baseline), arm=float(arm), delta=float(arm-baseline))
        return v
    return dict(pooled=restricted(complete),
                by_seed={s:restricted(complete & (np.arange(len(seeds))[:,None]==j))
                         for j,s in enumerate(seeds)},
                by_family={f:restricted(complete & ((np.arange(120)//40)==j))
                           for j,f in enumerate(FAMILIES)})


def repeat_events(data):
    """Nominate once on draw 1. Never use the confirmation draws to choose a skill."""
    m, s = data.shape[:2]
    first = data[:,:,:,0,:].reshape(m,s,3,3,40)
    others = ((first.sum(axis=-1,keepdims=True) - first)/39).reshape(m,s,3,120)
    fixed = winners(others,2)
    first_best = winners(data[:,:,:,0,:],2)
    unambiguous = (fixed.sum(axis=2)==1) & (first_best.sum(axis=2)==1)
    nominate = unambiguous & ~(fixed & first_best).any(axis=2)
    def chosen(mask):
        idx = mask.argmax(axis=2)[:,:,None,None,:]
        return np.take_along_axis(data,idx,axis=2).squeeze(axis=2)
    gains = chosen(first_best) - chosen(fixed)
    verify = gains[:,:,1:,:] > TOL
    top = winners(data[:,:,:,1:,:],2)
    unique = (top.sum(axis=2)==1) & (top & first_best[:,:,:,None,:]).any(axis=2)
    return dict(unambiguous=unambiguous, nominee=nominate, slot=first_best.argmax(axis=2),
                twice=nominate & verify.all(axis=2), unique_twice=nominate & unique.all(axis=2),
                first_gain=gains[:,:,0,:], held_gain=gains[:,:,1:,:].mean(axis=2),
                complete=(data > -100.).all(axis=(2,3)))


def repeat_table(ev, i, seeds, mask):
    def ratio(num, den):
        return float(num/den) if den else None
    def summary(use, slots=False):
        nominees = use & ev['nominee'][i]
        two = use & ev['twice'][i]
        n, nominees_n = int(use.sum()), int(nominees.sum())
        verified, top = int(two.sum()), int((use & ev['unique_twice'][i]).sum())
        gain = ev['held_gain'][i][nominees].sum()
        result = dict(cases=n, unambiguous=int((use & ev['unambiguous'][i]).sum()),
                      nominations=nominees_n, strict_repeats=verified, unique_top_all_three=top,
                      repeats_per_case=ratio(verified,n), repeats_per_nomination=ratio(verified,nominees_n),
                      first_draw_gain=ratio(ev['first_gain'][i][nominees].sum(),nominees_n),
                      held_out_gain=ratio(gain,nominees_n), gain_per_case=ratio(gain,n))
        if slots:
            result['strict_repeats_by_slot'] = np.bincount(ev['slot'][i][two], minlength=3).tolist()
        return result
    out = dict(pooled=summary(mask), by_seed={}, by_family={})
    for k,f in enumerate(FAMILIES):
        match = mask & ((np.arange(120)//40)==k)
        out['by_family'][f] = summary(match)
    for j,s in enumerate(seeds):
        match = mask & (np.arange(len(seeds))[:,None]==j)
        out['by_seed'][s] = summary(match, slots=True)
        out['by_seed'][s]['by_family'] = {
            f:summary(match & ((np.arange(120)//40)==k), slots=True) for k,f in enumerate(FAMILIES)}
    return out


def repeat_sensitivity(ev, idx, seeds):
    all_valid = ev['complete'][0] & ev['complete'][idx]
    all_cases = np.ones_like(all_valid)
    def paired(use):
        arm = repeat_table(ev,idx,seeds,use)
        base = repeat_table(ev,0,seeds,use)
        # These paired comparisons share denominators, unlike rates given a nomination.
        delta = {k:arm['pooled'][k] - base['pooled'][k] if use.any() else None
                 for k in ('gain_per_case','repeats_per_case')}
        return dict(arm=arm,baseline=base,pooled_delta=delta)
    return dict(penalized=paired(all_cases), common_valid=paired(all_valid))


def audit(stage, draws, seed, tracking):
    data, methods, seeds, strata, saved, ph, sig = load(stage, tracking)
    point, samples, counts = estimates(data,strata,draws,seed)
    repeat = repeat_events(data)
    output = dict(panel_sha=ph, frozen_signature=sig, scores_sha=digest(read(stage/'scores.json')),
                  checked_against_results_json=bool(saved),
                  baseline=methods[0], seeds=seeds, methods={})
    for i, method in enumerate(methods):
        runs = {}
        for j, s in enumerate(seeds):
            if saved:
                check_summary(saved['by_seed'][method][s], point[i,j], f'{method}/{s}')
            runs[s] = dict(metrics=metrics(point[i,j]), delta=metrics(point[i,j]-point[0,j]),
                           counts=summarize_counts({k:v[i,j] for k,v in counts.items()}),
                           skill_means=data[i,j].mean(axis=(1,2)).tolist())
        mean = point[i].mean(axis=0)
        if saved:
            check_summary(saved['means'][method],mean,method)
        delta_samples = samples[:,i]-samples[:,0]
        interval = np.quantile(delta_samples,[.025,.975],axis=0).T
        output['methods'][method] = dict(
            mean=metrics(mean), delta=metrics(mean-point[0].mean(axis=0)),
            paired_95=dict(zip(NAMES,interval.tolist())), by_seed=runs,
            clean_sensitivity=clean_sensitivity(data,i,seeds),
            repeat_sensitivity=repeat_sensitivity(repeat,i,seeds),
            counts=summarize_counts({k:v[i].sum() for k,v in counts.items()}))
    return output


def self_test():
    strata = np.arange(120).reshape(12,10)
    x = np.zeros((4,3,3,3,120))
    # A fixed dominant skill, three family specialists, rotating success and all ties.
    x[0,:,0] = 3.
    for j in range(3):
        x[1,:,j,:,j*40:j*40+40] = 3.
        x[2,:,j,j,:] = 9.
    point, samples, counts = estimates(x, strata, 141, 0)
    for a, series in enumerate([(3,3,0,0,3,3),(3,1,2,0,3,3),(3,3,0,0,3,0),(0,0,0,0,0,0)]):
        close(point[a][:,[0,1,2,3,4,8]],series,'analytic set and cross-draw scores')
        close(samples[:,a],point[a,0],'constant bootstrap')
    check((counts['unique_pairs'][0]==360).all() and (counts['unique_pairs'][3]==0).all()
          and (counts['tie_aware_matches'][2]==0).all(), 'tie logic')
    # One first-draw-only gain, one reliable gain, and one reliable gain where a third
    # skill wins the last two draws. A tie does not nominate a challenger.
    y = x[:2].copy()
    y[1] = y[0]
    y[1,:,1,:,0] = 5.
    y[1,:,1,0,1] = 5.
    y[1,:,1,:,2] = 4.
    y[1,:,2,1:,2] = 6.
    y[1,:,1,:,3] = 3.
    art = repeat_sensitivity(repeat_events(y),1,['1','2','3'])
    pooled = art['penalized']['arm']['pooled']
    check((pooled['nominations'],pooled['strict_repeats'],pooled['unique_top_all_three'])
          == (9,6,3), 'strict repeat counts')
    close(pooled['held_out_gain'],0.,'include reversals')
    y[0,:,2,2,0] = -100.
    art = repeat_sensitivity(repeat_events(y),1,['1','2','3'])
    check(art['common_valid']['arm']['pooled']['strict_repeats']==3 and
          art['common_valid']['baseline']['pooled']['cases']==357, 'common valid subset')
    for name in ('anchored','paired','procedure'):
        for stage in ('test','repeat'):
            docs = {'native':{'1':['a','b']},name:{'1':['a','c']}}
            plan = dict(namespace='shared')
            check_tag(plan,Path(name)/stage,docs,name,'1',0,'shared')
            check_tag(plan,Path(name)/stage,docs,name,'1',1,'fair-'+name+'-'+stage)
            try:
                check_tag(plan,Path(name)/stage,docs,name,'1',1,'shared')
            except ValueError:
                pass
            else:
                raise ValueError('Unshared skill reused the wrong namespace')
    x[1,0,0,0,0] = -100.
    check(clean_sensitivity(x,1,['1','2','3'])['pooled']['cases']==359,'masked failure')
    random = np.random.default_rng(123)
    x = random.normal(size=(4,3,3,3,120))
    points, draws, _ = estimates(x, strata, 3, 987)
    random = np.random.default_rng(987)
    ix = strata[np.arange(12)[None,:,None],random.integers(10,size=(3,12,10))].reshape(3,120)
    train = random.integers(3,size=(3,3))
    for k in range(3):
        resampled = np.take(x[:,train[k]],ix[k],axis=-1)
        exact = estimates(resampled,strata,1,123)[0].mean(axis=1)
        close(draws[k],exact,'crossed bootstrap')
    # Independent scalar check of winner stability using the other two draws.
    casewise = []
    for k in range(3):
        other = np.delete(x[1,0],k,axis=1).mean(axis=1)
        held = x[1,0,:,k,:]
        casewise.extend(held[other[:,i].argmax(),i] for i in range(120))
    close(points[1,0,8],np.mean(casewise),'held-out score')


def brief(results):
    """Compact readout. Rates stay as raw counts so ties and missing cases are visible."""
    print('stage\tmethod\tset\tset_delta\tpaired_95\twithin_family_gain\twithin_delta\t'
          'repeat/nominee/all\tgain_per_case\tcommon_valid_repeat/nominee/all\t'
          'common_valid_baseline_repeat/nominee/all\tcommon_valid_gain_delta')
    def counts(row):
        return f"{row['strict_repeats']}/{row['nominations']}/{row['cases']}"
    def num(x):
        return f'{x:.4f}' if x is not None else 'NA'
    for stage,result in results.items():
        for name,arm in result['methods'].items():
            strict = arm['repeat_sensitivity']
            full,valid = strict['penalized']['arm']['pooled'],strict['common_valid']
            print(stage,name,num(arm['mean']['set']),num(arm['delta']['set']),
                  ','.join(map(num,arm['paired_95']['set'])),num(arm['mean']['within_family_gain']),
                  num(arm['delta']['within_family_gain']),counts(full),num(full['gain_per_case']),
                  counts(valid['arm']['pooled']),counts(valid['baseline']['pooled']),
                  num(valid['pooled_delta']['gain_per_case']),sep='\t')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stages',nargs='*',type=Path)
    cli.add_argument('--draws',type=int,default=5000)
    cli.add_argument('--seed',type=int,default=20261212)
    cli.add_argument('--stdout',action='store_true')
    cli.add_argument('--brief',action='store_true',help='Print tab-separated summary without writing files')
    cli.add_argument('--self-test',action='store_true')
    args=cli.parse_args()
    if args.self_test:
        self_test()
        print('Offline checks passed')
        return
    check(args.draws>0,'Bootstrap draw count must be positive')
    stages=args.stages or sorted(p.parent for p in ROOT.rglob('scores.json')
                                 if (p.parent/'plan.json').is_file() and (p.parent/'frozen.json').is_file() and (p.parent/'instances.json').is_file())
    if not stages:
        cli.exit(1,'No completed wiki-study stages yet. No files written.\n')
    tracking={k:{} for k in ('cases','controls','tags')}
    results={}
    for stage in stages:
        path=stage.resolve()
        label=str(path.relative_to(ROOT)) if ROOT in path.parents else str(path)
        results[label]=audit(path,args.draws,args.seed,tracking)
    output=dict(bootstrap_draws=args.draws, bootstrap_seed=args.seed, notes=NOTES, stages=results)
    text=json.dumps(output,indent=2,allow_nan=False)+'\n'
    if args.brief:
        brief(results)
    elif args.stdout or args.stages:
        print(text,end='')
    else:
        target=ROOT/'paired-audit.json'
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT,delete=False) as f:
            f.write(text)
        Path(f.name).replace(target)
        print(target,', '.join(results))

if __name__=='__main__':
    main()
