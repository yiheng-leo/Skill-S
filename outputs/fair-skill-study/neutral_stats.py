"""Paired six-seed analysis of the two prospectively locked, shared-prior cohorts.

python3 -B neutral_stats.py --self-test
python3 -B neutral_stats.py --brief     # print only, after both blocks finish
python3 -B neutral_stats.py             # neutral-study/statistics.json

No model calls, generated code execution, interim output or early stopping.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import fmean, stdev
import tempfile

for v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[v]='1'
import numpy as np
from wiki_benefit import repeat_events, repeat_sensitivity

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'neutral-study'
BLOCKS = ('301','401')
SEEDS = tuple(str(s) for b in BLOCKS for s in range(int(b), int(b)+3))
METHODS = ('initial','native','skills','individual')
PAIRS = (('skills','native'),('skills','initial'),('skills','individual'),('native','initial'))
FAMILIES = ('tsp','cvrp','bp')
PRIMARY = ('set','gain','within_family_gain')
NAMES = (*PRIMARY,'worst_fifth','best_single',*FAMILIES)
T975 = 2.570581835636314  # 97.5th percentile of Student t with 5 degrees of freedom.
DRAWS, RNG_SEED = 10000, 301401
NOTES = [
    'Every difference is the first method minus the second, in score points. Higher is better. Zero is parity with the reference heuristic. Failures stay at -100.',
    'Each seed has 120 test cases. Three seeds share each panel. The observation for paired t inference is a training seed, not an individual case. The two panels and the training instances are fixed for that interval.',
    'Average three fresh code draws for each case and text. The oracle picks the best text per case, then averages cases. Gain subtracts the best individual text in hindsight. Within-family gain subtracts the best fixed text per problem in hindsight. Worst fifth averages each set’s 24 lowest scores.',
    'The main interval is an unadjusted two-sided 95% paired Student t interval with 5 degrees of freedom. Six seed differences and two panels provide limited evidence. The protocol uses operational screens, not significance thresholds or a SOTA benchmark.',
    'Both sensitivities resample 10 cases in each of 12 problem/group/size strata in each block. All methods and seeds in one block see the same sampled cases. The crossed sensitivity additionally resamples three paired seeds within each block. Draws and panels themselves are never resampled. Recompute fixed winners, tail and gains in each sample.',
    'Percentile bounds are descriptive and condition on recorded code draws. Repeated skills in different slots are allowed. Shared final pools make individual a final-choice ablation, not independent training.',
    'Strict repeat diagnostic uses draw 1 to pick a unique fixed family skill on the other 39 cases. Only nominate a different skill if it uniquely wins this case on draw 1. Count strict wins over that family skill on BOTH remaining draws. Include reversals in held-out gain. Paired common-valid results require all 18 scores valid. Counted cases share programs.',
    'For selection-based routing and the 36 label permutations run policy_audit.py on both cohorts. Recalibration there uses the same newly generated programs on the 36 selection cases. These oracle intervals alone do not establish practical retrieval.'
]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def close(a,b,label):
    check(np.allclose(a,b,rtol=0,atol=1e-10), 'Disagrees with stored '+label)


def read(path):
    return json.loads(path.read_text())


def sha(item):
    data=json.dumps(item,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    return hashlib.sha256(data.encode()).hexdigest()


def summarize(x):
    """Input shape (..., 3 skill slots, 120 cases). Reoptimize after every resample."""
    oracle=x.max(axis=-2)
    score=oracle.mean(axis=-1)
    single=x.mean(axis=-1).max(axis=-1)
    fam=oracle.reshape(*oracle.shape[:-1],3,40).mean(axis=-1)
    family_best=x.reshape(*x.shape[:-1],3,40).mean(axis=-1).max(axis=-2)
    tail=np.partition(oracle,23,axis=-1)[...,:24].mean(axis=-1)
    return np.stack([score,score-single,score-family_best.mean(axis=-1),tail,single,
                     *np.moveaxis(fam,-1,0)],axis=-1)


def from_saved(row):
    return [row[k] for k in NAMES[:-3]]+[row['by_family'][f] for f in FAMILIES]


def validate_block(block,panel,plan,frozen,raw,res):
    seeds=SEEDS[:3] if block=='301' else SEEDS[3:]
    check(plan['seeds']==list(map(int,seeds)) and plan['methods']==list(METHODS)
          and (plan['repetitions'],plan['skill_slots'],plan['drafts'],plan['opportunities'])==(3,3,2,36),
          f'{block} changed seed or budget')
    docs=frozen['docs']
    check(plan==frozen['plan'] and frozen['signature']==sha([plan,docs])==res['signature']==raw['signature'],
          'Frozen texts or plan changed')
    check(sha(panel)==plan['panel_sha']==raw['panel_hash']==res['panel_sha'],'Case panel mismatch')
    check(set(docs)==set(raw['results'])==set(res['by_seed'])==set(res['means'])==set(METHODS),
          'All four arms required')
    ids=[c['id'] for c in panel]
    check(len(set(ids))==120 and [c['family'] for c in panel]==[f for f in FAMILIES for _ in range(40)],
          'Expected 40 test cases per problem')
    strata=defaultdict(list)
    for i,c in enumerate(panel):
        strata[c['family'],c['group'],c['size']].append(i)
    check(len(strata)==12 and all(len(v)==10 for v in strata.values()),'Malformed strata')
    x=np.empty((4,3,3,3,120))
    point=np.empty((4,3,len(NAMES)))
    seen={}
    for m,method in enumerate(METHODS):
        bank=raw['results'][method]
        check(set(bank)==set(docs[method])==set(res['by_seed'][method])==set(seeds),'Unpaired seed')
        for k,s in enumerate(seeds):
            rows=bank[s]
            texts=docs[method][s]
            if method=='initial':
                check(sha(texts)==plan['initial_sha'],'Initial texts changed')
            if method=='individual':
                kept=docs['skills'][s]
                check(all(t==texts[j] for j,t in enumerate(kept) if t in texts),
                      'Common ablation skill changed slot')
            check(len(texts)==3 and all(t.strip() for t in texts),'Expected three nonempty texts')
            check(len(rows)==9 and {(r['slot'],r['rep']) for r in rows}
                  == {(j,r) for j in range(3) for r in range(1,4)},'Missing program draw')
            for row in rows:
                j,r=row['slot'],row['rep']
                h=sha(texts[j])
                tag=f"{plan['namespace']}/{s}/{j}/{r}/{h[:24]}"
                check(row['seed']==int(s) and row['method']==method and row['tag']==tag
                      and row['skill_sha']==h and set(row['sources'])==set(FAMILIES),'Incorrect draw identity')
                sig=sha([h,row['sources'],row['scores'],row['errors']])
                check(seen.setdefault(tag,sig)==sig,'A reused program changed results')
                values=np.asarray(row['scores'],float)
                check(values.shape==(120,) and np.isfinite(values).all() and values.min()>=-100
                      and sorted(e['case'] for e in row['errors'])==
                      sorted(ids[i] for i in np.flatnonzero(values==-100)),'Invalid scores or log')
                x[m,k,j,r-1]=values
            saved=res['by_seed'][method][s]
            per=x[m,k].mean(axis=1)
            close(saved['per_instance_skill'],per,'per-skill scores')
            close(saved['per_instance_set'],per.max(axis=0),'per-instance oracle')
            close(saved['invalid_case_draws'],(x[m,k]==-100).sum(),'invalid count')
            point[m,k]=from_saved(saved)
            close(point[m,k],summarize(per),f'{method}/{s} scores')
        close(point[m].mean(axis=0),from_saved(res['means'][method]),'method means')
    check(len(seen)==res['unique_draws'],'Unique program count changed')
    for a,b in PAIRS:
        difference=point[METHODS.index(a),:,0]-point[METHODS.index(b),:,0]
        reported=res['comparisons'][a+' vs '+b]
        close([reported['by_seed'][s] for s in seeds],difference,'paired deltas')
        close(reported['delta'],difference.mean(),'paired difference mean')
    return x,point,np.array(list(strata.values())),dict(
        panel_sha=sha(panel),signature=frozen['signature'],scores_sha=sha(raw),results_sha=sha(res),
        shared_slots_skills_individual={s:sum(u==v for u,v in zip(docs['skills'][s],docs['individual'][s]))
                                        for s in seeds})


def load():
    paths={b:OUT/('cohort-'+b) for b in BLOCKS}
    required=('instances','plan','frozen','scores','results')
    missing=[f'{b}/{k}' for b,p in paths.items() for k in required if not (p/(k+'.json')).is_file()]
    if missing:
        raise SystemExit('Both locked cohorts must finish. No output written. Missing '+', '.join(missing))
    lock=read(OUT/'locked.json')
    for path,expected in lock['training_code'].items():
        check(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected,
              f'Locked source changed: {path}. Reconcile before analyzing.')
    data,point,strata,hashes=[],[],[],{}
    maps=set()
    for b,p in paths.items():
        inputs=[read(p/(k+'.json')) for k in required]
        panel,plan=inputs[:2]
        check(plan==lock['panels'][b],'Plan differs from original lock')
        for c in panel:
            fp=sha({k:v for k,v in c.items() if k not in ('id','seed','size','group')})
            check(fp not in maps,'Duplicate or overlapping test case')
            maps.add(fp)
        x,y,z,h=validate_block(b,*inputs)
        data.append(x)
        point.append(y)
        strata.append(z)
        hashes[b]=h
    check(lock['panels']['301']['initial_sha']==lock['panels']['401']['initial_sha']
          and lock['panels']['301']['training_cases']==lock['panels']['401']['training_cases'],
          'Cohorts do not use the same priors and training data')
    return np.concatenate(data,axis=1),np.concatenate(point,axis=1),np.stack(strata),hashes


def bootstrap(means,strata,n=DRAWS,seed=RNG_SEED):
    """Crossed, paired resampling within block, keeping 120 cases and 3 seeds per block."""
    rng=np.random.default_rng(seed)
    samples=np.zeros((2,n,len(METHODS),len(NAMES)))
    for bi,groups in enumerate(strata):
        current=means[:,bi*3:bi*3+3]
        for lo in range(0,n,48):
            count=min(48,n-lo)
            ix=groups[np.arange(12)[None,:,None],rng.integers(10,size=(count,12,10))].reshape(count,120)
            sampled=np.take(current,ix,axis=-1).transpose(3,0,1,2,4)
            values=summarize(sampled)
            seeds=rng.integers(3,size=(count,3))
            crossed=np.take_along_axis(values,seeds[:,None,:,None],axis=2)
            samples[0,lo:lo+count]+=values.mean(axis=2)/2
            samples[1,lo:lo+count]+=crossed.mean(axis=2)/2
    return samples


def t_interval(x):
    check(len(x)==6,'Expected six paired observations')
    mu=fmean(x)
    half=T975*stdev(x)/math.sqrt(6)
    return [mu-half,mu+half]


def statistics(rows,samples):
    stats={}
    percentiles=np.quantile(samples,[.025,.975],axis=1)
    for k,name in enumerate(NAMES):
        six=rows[:,k].tolist()
        blocks={}
        for i,b in enumerate(BLOCKS):
            x=six[3*i:3*i+3]
            blocks[b]=dict(mean=fmean(x),positive=sum(v>0 for v in x),negative=sum(v<0 for v in x),
                           tied=sum(v==0 for v in x),at_least_minus_half=sum(v>=-.5 for v in x))
        stats[name]=dict(by_seed=dict(zip(SEEDS,six)),mean=fmean(six),blocks=blocks,
                         t95_df5=t_interval(six),case95=percentiles[:,0,k].tolist(),
                         crossed95=percentiles[:,1,k].tolist())
    return stats


def decisions(methods,comparisons):
    own=methods['skills']
    vs=comparisons['skills vs native']
    blocks={}
    for b in BLOCKS:
        p=vs['set']['blocks'][b]
        flags=dict(mean_at_least_minus_half=p['mean']>=-.5,at_least_two_seeds_near=p['at_least_minus_half']>=2,
                   set_above_reference=own['set']['blocks'][b]['mean']>0,
                   higher_gain=vs['gain']['blocks'][b]['mean']>0,
                   higher_within_family_gain=vs['within_family_gain']['blocks'][b]['mean']>0)
        blocks[b]=dict(**flags,joint_screen=all(flags.values()))
    exceptions={f:own[f]['mean'] for f in FAMILIES if own[f]['mean']<=0}
    stable={}
    for contrast,entry in comparisons.items():
        stable[contrast]={}
        for name,value in entry.items():
            bs=value['blocks'].values()
            stable[contrast][name]=dict(
                higher_both_blocks=all(b['mean']>0 and b['positive']>=2 for b in bs),
                lower_both_blocks=all(b['mean']<0 and b['negative']>=2 for b in bs))
    uncertainty={}
    for interval in ('t95_df5','case95','crossed95'):
        uncertainty[interval]=dict(
            all_three_primary_lower_bounds_positive=all(vs[k][interval][0]>0 for k in PRIMARY),
            set_lower_bound_above_minus_half=vs['set'][interval][0]>-.5,
            both_gain_lower_bounds_positive=all(vs[k][interval][0]>0 for k in PRIMARY[1:]))
    joint=all(v['joint_screen'] for v in blocks.values())
    return dict(primary='skills vs native',blocks=blocks,
                both_blocks_pass_joint_screen=joint,nonpositive_family_exceptions=exceptions,
                joint_screen_and_all_families_above_reference=joint and not exceptions,
                stable_direction=stable,interval_checks=uncertainty)


def analyze(x,point,strata,hashes,draws=DRAWS):
    sampled=bootstrap(x.mean(axis=3),strata,n=draws)
    methods,contrasts,invalid,repeat={},{},{},{}
    events=repeat_events(x)
    base=METHODS.index('native')
    for i,m in enumerate(METHODS):
        methods[m]=statistics(point[i],sampled[:,:,i])
        counts=(x[i]==-100).sum(axis=(1,2,3))
        invalid[m]=dict(by_seed=dict(zip(SEEDS,counts.tolist())),total=int(counts.sum()),
                        denominator=int(x[i].size),by_family=dict(zip(FAMILIES,
                        (x[i].reshape(6,3,3,3,40)==-100).sum(axis=(0,1,2,4)).tolist())))
        # Keep the native arm first for the paired complete-case sensitivity.
        ordered={name:values[[base,i]] for name,values in events.items()}
        repeat[m]=repeat_sensitivity(ordered,1,SEEDS)
    for a,b in PAIRS:
        i,j=METHODS.index(a),METHODS.index(b)
        contrasts[a+' vs '+b]=statistics(point[i]-point[j],sampled[:,:,i]-sampled[:,:,j])
    return dict(notes=NOTES,hashes=hashes,seeds=SEEDS,bootstrap=dict(draws=draws,seed=RNG_SEED),
                methods=methods,paired=contrasts,gates=decisions(methods,contrasts),invalid=invalid,
                repeat_sensitivity=repeat)


def brief(result):
    print('contrast\tmeasure\tmean\tt95_df5\tcase95\tcrossed95\tdifferences_301_to_403')
    for key,v in result['paired'].items():
        for name in (*PRIMARY,'worst_fifth'):
            z=v[name]
            def seq(values):
                return ','.join(f'{x:.4f}' for x in values)
            print(key,name,f"{z['mean']:.4f}",seq(z['t95_df5']),seq(z['case95']),seq(z['crossed95']),
                  seq(z['by_seed'].values()),sep='\t')
    print('Joint screen by block',result['gates']['blocks'])
    print('Family exceptions',result['gates']['nonpositive_family_exceptions'])


def self_test():
    rng=np.random.default_rng(4)
    x=rng.normal(size=(4,6,3,3,120))
    # The individual ablation can select exactly the same set as Skill-S.
    x[3]=x[2]
    for m in range(4):
        x[m,0,2,2,0]=-100.
    strata=np.tile(np.arange(120).reshape(1,12,10),(2,1,1))
    point=summarize(x.mean(axis=3))
    out=analyze(x,point,strata,{},draws=100)
    for z in out['paired']['skills vs individual'].values():
        check(z['mean']==0 and all(z[k]==[0.,0.] for k in ('t95_df5','case95','crossed95')),
              'Shared ablation lost its exact tie')
    check(out['invalid']['native']['by_family']==dict(tsp=1,cvrp=0,bp=0),'Incorrect invalid counts')
    close(t_interval([1,2,3,4,5,6]),[1.536685693019676,5.463314306980324],'paired t example')
    # Replay case and crossed seed sampling directly, including winner changes and tail.
    means=x.mean(axis=3)
    replay=np.random.default_rng(91)
    check_sample=np.zeros((2,4,len(NAMES)))
    for bi in range(2):
        indices=replay.integers(10,size=(1,12,10))[0]
        ids=[strata[bi,j,q] for j,row in enumerate(indices) for q in row]
        sampled_seeds=replay.integers(3,size=(1,3))[0]
        for mode,selected in enumerate((range(3),sampled_seeds)):
            for m in range(4):
                for s in selected:
                    panel=means[m,3*bi+s][:,ids]
                    best=[max(t) for t in zip(*panel)]
                    fixed=max(map(fmean,panel))
                    by_f=[fmean(best[j:j+40]) for j in (0,40,80)]
                    per_f=[max(fmean(slot[j:j+40]) for slot in panel) for j in (0,40,80)]
                    score=fmean(best)
                    check_sample[mode,m]+=np.array([score,score-fixed,score-fmean(per_f),
                                                     fmean(sorted(best)[:24]),fixed,*by_f])/6
    close(bootstrap(means,strata,n=1,seed=91)[:,0],check_sample,'bootstrap replay')
    trial=np.zeros((6,len(NAMES)))
    trial[:,0]=[-.5,-.5,-.5,.2,-.1,.1]
    trial[:,1:3]=.1
    own=np.full_like(trial,1.)
    own[:,-1]=0.
    stub=np.zeros((2,1,len(NAMES)))
    def gate():
        return decisions({'skills':statistics(own,stub)},{'skills vs native':statistics(trial,stub)})
    check(gate()['both_blocks_pass_joint_screen'] and gate()['nonpositive_family_exceptions']=={'bp':0.},
          'Margin equality or zero-family exception was dropped')
    trial[0,0]=-.51
    check(not gate()['both_blocks_pass_joint_screen'],'Below-margin block was allowed')
    trial[:,0]=[.2,.3,-.1,.1,.2,-.1]
    check(gate()['stable_direction']['skills vs native']['set']['higher_both_blocks'],'Stable wins')
    trial[:,0]*=-1
    check(gate()['stable_direction']['skills vs native']['set']['lower_both_blocks'],'Stable losses')
    trial[2,1]=-.2
    check(not gate()['blocks']['301']['higher_gain'],'Tied gain counted as positive')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--brief',action='store_true')
    args=parser.parse_args()
    if args.self_test:
        self_test()
        print('Offline statistical checks passed')
        return
    result=analyze(*load())
    if args.brief:
        brief(result)
        return
    target=OUT/'statistics.json'
    text=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+'\n'
    with tempfile.NamedTemporaryFile(mode='w',dir=OUT,delete=False) as f:
        f.write(text)
    Path(f.name).replace(target)
    print(target)


if __name__=='__main__':
    main()
