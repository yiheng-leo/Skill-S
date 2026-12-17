"""Offline evaluation of lookup policies fitted on 36 selection cases.

python3 -B policy_audit.py                # write policy-audit.json and policy-audit-zh.md
python3 -B policy_audit.py --brief        # print compact summary only
python3 -B policy_audit.py --self-test    # analytic checks
python3 -B policy_audit.py --brief hybrid/confirmation replication/confirmation

Only cached JSON is read. No training, model calls or generated code execution.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
from itertools import permutations, product
import json
import math
from pathlib import Path
from statistics import fmean
import tempfile

ROOT = Path(__file__).resolve().parent
STUDIES = ('wiki-study', 'neutral-study')
FAMILIES = ('tsp','cvrp','bp')
POLICIES = ('global','family','group','size')
SLOT = range(3)
PERMS = tuple(permutations(SLOT))
NOTES = [
    'Recalibration with NEW programs. For each frozen skill, use the three fresh code draws also used on test. Average each skill on each of the original 36 selection cases before making choices.',
    'Fit lookup tables on 36 cases only. Select one slot globally, per problem (12 cases), per problem and group (6), or per problem, group and size (3). Exact ties go to the lowest slot, starting at 0.',
    'Look up the slot for each of the 120 held-out cases, without reading its outcome. Each score averages the three program draws of the chosen skill. A known group label is required for the two finer policies.',
    'These 36 cases also guided training. They are not a fresh validation set. The lookup policies recalibrate newly generated programs. They do not estimate what happens if the programs are thrown away and generated again.',
    'Oracle is the best skill per test case after averaging its three draws. It sees test outcomes and is only an upper bound on these policies. Invalid scores remain at -100. Zero is the fixed heuristic reference.',
    'Optional scramble preserves all programs. Keep the first draw fixed. Relabel slots independently in draws 2 and 3 across all 6 x 6 possibilities, including identity. For each problem every case uses the same permutation, never a new one per case.',
    'Report the true oracle and within-family gain minus the corresponding pseudo-set means. Within-family gain is oracle minus the best single slot on that same problem on test. Both measures average over problems. This is a sensitivity diagnostic, not a significance test or an estimate of causal effects.',
]


def read(path):
    return json.loads(path.read_text())


def sha(x, compact=True):
    options = dict(sort_keys=True, ensure_ascii=False)
    if compact:
        options['separators'] = (',',':')
    return hashlib.sha256(json.dumps(x,**options).encode()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def write(path,text):
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as stream:
        stream.write(text)
    Path(stream.name).replace(path)


def case_key(c):
    f = c['family']
    size = len(c['items']) if f=='bp' else len(c['coordinates']) - int(f=='cvrp')
    return f,c['group'],size


def validate_panels(training,panel):
    selection = training['selection']
    require(len(selection)==36 and len(panel)==120,'Expected 36 selection and 120 test cases')
    for rows,n in [(selection,3),(panel,10)]:
        require(len({c['id'] for c in rows})==len(rows), 'Duplicate case ID')
        for depth,expected in enumerate((12*n,4*n,2*n,n)):
            counts=Counter(case_key(c)[:depth] for c in rows)
            require(set(counts.values())=={expected},f'Unbalanced cases at depth {depth}')
    require(set(map(case_key,selection))==set(map(case_key,panel)),'Different group or size labels')
    require([c['family'] for c in selection]==list(FAMILIES)*12,'Selection order changed')
    require([c['family'] for c in panel]==[f for f in FAMILIES for _ in range(40)],'Test order changed')
    def fp(c):
        return sha({k:v for k,v in c.items() if k not in ('id','group','size','seed')})
    test_keys=set(map(fp,panel))
    require(len(test_keys)==120 and not test_keys.intersection(map(fp,training['design']+selection)),
            'Duplicate or overlapping test cases')


def validate_vector(values,n):
    require(len(values)==n and all(math.isfinite(v) and v>=-100 for v in values),'Invalid score vector')


@lru_cache(maxsize=2048)
def read_draw(tag):
    p = (ROOT/'records'/(tag+'.json')).resolve()
    p.relative_to((ROOT/'records').resolve())
    record=read(p)
    require(record['tag']==tag and record['mode']=='sequential' and
            record['signature']==sha([tag,record['skill'],'sequential'],compact=False),
            f'Invalid selection record {tag}')
    validate_vector(record['selection'],36)
    return sha(record['skill']),sha(record['sources']),record['selection']


def load_rows(rows,texts,method,seed,panel,seen,namespace=None):
    require(len(rows)==9 and {(v['slot'],v['rep']) for v in rows}==set(product(SLOT,(1,2,3))),
            f'Incomplete readout {method}/{seed}')
    sel=[[None]*3 for _ in SLOT]
    test=[[None]*3 for _ in SLOT]
    tags=[]
    for row in sorted(rows,key=lambda r:(r['slot'],r['rep'])):
        j,r,tag=row['slot'],row['rep'],row['tag']
        expected=sha(texts[j])
        prefix=namespace or tag.split('/')[0]
        require(row['method']==method and str(row['seed'])==seed and row['skill_sha']==expected
                and tag==f'{prefix}/{seed}/{j}/{r}/{expected[:24]}',f'Incorrect tag {tag}')
        doc,src,selection=read_draw(tag)
        require(doc==expected and src==sha(row['sources']),f'Different selection/test code {tag}')
        validate_vector(row['scores'],120)
        require(sorted(e['case'] for e in row['errors']) ==
                sorted(c['id'] for c,x in zip(panel,row['scores']) if x==-100),f'Failure log {tag}')
        signature=sha([doc,src,selection,row['scores']])
        require(seen.setdefault(tag,signature)==signature,f'Different outcomes for shared code {tag}')
        sel[j][r-1],test[j][r-1]=selection,row['scores']
        tags.append(tag)
    return sel,test,tags


def average_draws(draws):
    return [[fmean(row) for row in zip(*triple)] for triple in draws]


def fit(selection,calibrated,depth):
    """No test values or test labels can enter the fitted lookup table."""
    groups=defaultdict(list)
    for i,c in enumerate(selection):
        groups[case_key(c)[:depth]].append(i)
    lookup={}
    for key,indices in sorted(groups.items()):
        scores=[fmean(calibrated[j][i] for i in indices) for j in SLOT]
        best=max(SLOT,key=lambda j:(scores[j],-j))
        lookup[key]=dict(slot=best,means=scores,n=len(indices),tie=scores.count(scores[best])>1)
    return lookup


def profile(values,panel):
    return dict(score=fmean(values), by_family={
        f:fmean(v for c,v in zip(panel,values) if c['family']==f) for f in FAMILIES})


def scramble(draws,panel):
    """Exact per-family enumeration. The reported pooled means are linear in families."""
    per_family={}
    for f in FAMILIES:
        ix=[i for i,c in enumerate(panel) if c['family']==f]
        results=[]
        for p,q in product(PERMS,repeat=2):
            pseudo=[[fmean((draws[j][0][i],draws[p[j]][1][i],draws[q[j]][2][i]))
                     for i in ix] for j in SLOT]
            score=fmean(map(max,zip(*pseudo)))
            results.append((score, score-max(map(fmean,pseudo))))
        row={}
        for k,label in enumerate(('set','within_family_gain')):
            actual=results[0][k]
            null=fmean(r[k] for r in results)
            row.update({label:actual,'scrambled_'+label:null,'excess_'+label:actual-null})
        per_family[f]=row
    return dict(assignments_per_family=36,by_family=per_family,mean=average(list(per_family.values())))


def evaluate(sel,test,selection,panel,shuffle):
    calibrated=average_draws(sel)
    lookups=[fit(selection,calibrated,d) for d in range(4)]
    # Freeze all policy choices before reading any test score.
    choices=[[lookup[case_key(c)[:d]]['slot'] for c in panel] for d,lookup in enumerate(lookups)]
    scored=average_draws(test)
    oracle=list(map(max,zip(*scored)))
    table={'oracle':profile(oracle,panel)}
    for name,lookup,slots in zip(POLICIES,lookups,choices):
        values=[scored[slot][i] for i,slot in enumerate(slots)]
        item=profile(values,panel)
        require(item['score']<=table['oracle']['score']+1e-10,'Policy exceeds its upper bound')
        table[name]=dict(**item,lookup={'/'.join(map(str,key)) or 'all':v for key,v in lookup.items()},
                         test_slot_counts=[slots.count(j) for j in SLOT],
                         invalid_test_draws=sum(test[j][r][i]==-100
                                                for i,j in enumerate(slots) for r in SLOT))
    for row in table.values():
        row['vs_global']=row['score']-table['global']['score']
        row['below_oracle']=table['oracle']['score']-row['score']
    result=dict(policies=table,selection_invalid=sum(v==-100 for a in sel for b in a for v in b),
                test_invalid=sum(v==-100 for a in test for b in a for v in b))
    if shuffle:
        result['scramble']=scramble(test,panel)
        require(abs(result['scramble']['mean']['set']-table['oracle']['score'])<1e-10,
                'Identity permutation changed the set score')
    return result


def average(records):
    return {k:fmean(r[k] for r in records) for k in records[0]}


def aggregate(runs,shuffle):
    result={}
    for name in (*POLICIES,'oracle'):
        values=[r['policies'][name] for r in runs.values()]
        result[name]={k:fmean(r[k] for r in values) for k in ('score','vs_global','below_oracle')}
        result[name]['by_family']=average([v['by_family'] for v in values])
    if shuffle:
        result['scramble']=average([r['scramble']['mean'] for r in runs.values()])
        result['scramble_by_family']={f:average([r['scramble']['by_family'][f] for r in runs.values()])
                                      for f in FAMILIES}
    return result


def audit(stage,training,seen,shuffle):
    frozen,panel,raw=[read(stage/(key+'.json')) for key in ('frozen','instances','scores')]
    plan,docs=frozen['plan'],frozen['docs']
    require(sha([plan,docs])==frozen['signature']==raw['signature'],'Changed final skill set')
    require(sha(panel)==raw['panel_hash']==plan.get('panel_sha',plan.get('panel_digest',sha(panel))),
            'Wrong test panel')
    validate_panels(training,panel)
    if (stage/'plan.json').exists():
        require(plan==read(stage/'plan.json') and plan['training_cases']==sha(training)
                and plan['repetitions']==3 and plan['drafts']==2,'Frozen evaluation plan changed')
    baseline='native' if 'native' in docs else 'SkillOpt'
    require(baseline in docs and set(raw['results'])==set(docs),'Missing control arm')
    seeds=[str(v) for v in plan.get('seeds',plan.get('training_seeds',[]))]
    require(len(seeds)==len(set(seeds))==3,'Unexpected seed count')
    results=read(stage/'results.json') if (stage/'results.json').exists() else {}
    methods={}
    for m,records in raw['results'].items():
        require(set(seeds)==set(records)==set(docs[m]),'Unpaired seeds')
        runs={}
        for s in seeds:
            # Neutral controls share one namespace. Wiki arms can use separate prefixes.
            namespace=plan.get('namespace') if m in ('native','original','initial','skills','wiki','wiki-peer') else None
            require(len(docs[m][s])==3,'Expected three skill slots')
            sel,test,tags=load_rows(records[s],docs[m][s],m,s,panel,seen,namespace)
            run=evaluate(sel,test,training['selection'],panel,shuffle)
            run['tags']=tags
            run['selection_sha']=sha(sel)
            run['distinct_texts']=len(set(docs[m][s]))
            if results:
                saved=results['by_seed'][m][s]
                require(abs(saved['set']-run['policies']['oracle']['score'])<1e-10,
                        f'Oracle did not match the primary report {m}/{s}')
                if shuffle and 'within_family_gain' in saved:
                    require(abs(saved['within_family_gain']-run['scramble']['mean']['within_family_gain'])<1e-10,
                            f'Identity permutation did not match {m}/{s}')
            runs[s]=run
        methods[m]=dict(by_seed=runs,mean=aggregate(runs,shuffle))
    for row in methods.values():
        for name in (*POLICIES,'oracle'):
            def delta(s):
                return (row['by_seed'][s]['policies'][name]['score']
                        -methods[baseline]['by_seed'][s]['policies'][name]['score'])
            differences={s:delta(s) for s in seeds}
            row['mean'][name].update(vs_native=fmean(differences.values()),vs_native_by_seed=differences)
    return dict(panel_sha=sha(panel),frozen_sha=frozen['signature'],scores_sha=sha(raw),baseline=baseline,
                seeds=seeds,methods=methods)


def short_table(stages):
    header='stage\tmethod\tglobal\tfamily\tgroup\tsize\toracle'
    if any('scramble' in r['mean'] for s in stages.values() for r in s['methods'].values()):
        header+='\tscrambled_oracle\twithin\tscrambled_within'
    rows=[header]
    for phase,stage in stages.items():
        for m,result in stage['methods'].items():
            r=result['mean']
            values=[r[name]['score'] for name in (*POLICIES,'oracle')]
            if 'scramble' in r:
                values.extend(r['scramble'][k] for k in ('scrambled_set','within_family_gain','scrambled_within_family_gain'))
            rows.append('\t'.join([phase,m]+[f'{v:.4f}' for v in values]))
    return '\n'.join(rows)


def report(stages,shuffle):
    lines=['# 看测试答案之前，能选对 skill 吗？','',
           '每个方法先固定 3 个 skill。每个 skill 在每个问题上重新生成 3 份程序。我们用这些**新程序**在 36 道 selection 题上的成绩，重新决定选哪个 skill。测试时保留同一批程序。这里直接读取已保存的成绩。','',
           '比如要做一道 TSP 题，按问题选就看 12 道 TSP selection 题。已知它属于 clustered 组，就可以只看同组的 6 道题。再按城市数选，就只剩 3 道。每道题先平均同一 skill 的 3 份程序。每种规则都在看测试分数前选好 skill。如果均分相同，选编号小的。','',
           '这 36 道题也参加过训练。细分规则需要事先知道测试题的组别。表里的 oracle 可以看完每道测试题的得分，再逐题选最高分。它是可达到的上限，用来衡量提前选择的损失。','',
           '每行平均了 3 个 seed，每个 seed 有 120 道测试题。分数越高越好，0 表示与参考算法相同，失败保留 −100。','']
    for stage,info in stages.items():
        lines.extend([f'## {stage}','','|方法|固定一个 skill|按问题|再分组|再分大小|oracle|',
                      '|---|---:|---:|---:|---:|---:|'])
        for m,item in info['methods'].items():
            row=item['mean']
            lines.append('|'+m+'|'+'|'.join(f"{row[v]['score']:.3f}" for v in (*POLICIES,'oracle'))+'|')
        lines.append('')
        if shuffle:
            lines.extend(['只打乱第 2 和第 3 次生成的程序分别属于哪个 skill。每个问题遍历 36 种配对，包含原配对。同一问题的所有测试题共用一种配对。问题内互补收益等于逐题选的分数减去该问题中固定一个 skill 能得到的最高测试均分。这个对照只帮助解释波动，不能证明因果关系。','',
                          '|方法|实际 oracle|打乱后 oracle|实际问题内互补收益|打乱后收益|',
                          '|---|---:|---:|---:|---:|'])
            for m,item in info['methods'].items():
                row=item['mean']['scramble']
                lines.append('|'+m+'|'+'|'.join(f'{row[v]:.3f}' for v in (
                    'set','scrambled_set','within_family_gain','scrambled_within_family_gain'))+'|')
            lines.append('')
    return '\n'.join(lines)


def self_test():
    cases=read(ROOT/'instances.json')
    select=cases['selection']
    panel=[next(c for c in select if case_key(c)==key)
           for key in sorted(set(map(case_key,select)),key=lambda k:(FAMILIES.index(k[0]),k[1],k[2]))
           for _ in range(10)]
    keys=sorted(set(map(case_key,select)))
    def perfect(rows):
        return [[[3. if keys.index(case_key(c))%3==j else 0. for c in rows] for _ in SLOT] for j in SLOT]
    x=evaluate(perfect(select),perfect(panel),select,panel,True)
    policies=x['policies']
    require(policies['size']['score']==policies['oracle']['score']==3. and
            policies['global']['score']==1. and policies['global']['lookup']['all']['slot']==0,
            'Tie rule or size-specific policy is wrong')
    require(x['scramble']['mean']['excess_set']>0.,'Permutation failed to break stable skill identity')
    # Test values can change performance but must never change the lookup table.
    zero=[[[0.]*120 for _ in SLOT] for _ in SLOT]
    y=evaluate(perfect(select),zero,select,panel,True)
    require(all(policies[n]['lookup']==y['policies'][n]['lookup'] for n in POLICIES),'Test leakage')
    require(y['scramble']['mean']['excess_set']==0.,'Identical skills changed after scrambling')
    # If draw 1 gives slot 0 an advantage and draw 2 gives it an equal disadvantage,
    # identity averages to 0. 24 of 36 permutations move the disadvantage elsewhere.
    z=[[[0.]*120 for _ in SLOT] for _ in SLOT]
    z[0][0]=[3.]*120
    z[0][1]=[-3.]*120
    null=scramble(z,panel)['mean']
    require(abs(null['scrambled_set']-2/3)<1e-10 and null['set']==0.
            and null['scrambled_within_family_gain']==0.,'Incorrect permutation averaging')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stages',nargs='*',type=Path)
    parser.add_argument('--no-scramble',action='store_true')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--brief',action='store_true')
    parser.add_argument('--stdout',action='store_true')
    args=parser.parse_args()
    if args.self_test:
        self_test()
        print('Offline checks passed')
        return
    shuffle=not args.no_scramble
    folders=args.stages or sorted(p.parent for name in STUDIES for p in (ROOT/name).rglob('scores.json')
                                  if (p.parent/'frozen.json').is_file() and (p.parent/'plan.json').is_file())
    if not folders:
        parser.exit(1,'No scored wiki or neutral stages yet. No files written.\n')
    stages={}
    seen={}
    training=read(ROOT/'instances.json')
    for stage in folders:
        p=stage.resolve()
        label=str(p.relative_to(ROOT)) if ROOT in p.parents else str(p)
        stages[label]=audit(p,training,seen,shuffle)
    output=dict(notes=NOTES,shuffle=shuffle,training_sha=sha(training),stages=stages)
    if args.brief:
        print(short_table(stages))
    elif args.stdout or args.stages:
        print(json.dumps(output,ensure_ascii=False,allow_nan=False))
    else:
        write(ROOT/'policy-audit.json',json.dumps(output,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
        write(ROOT/'policy-audit-zh.md',report(stages,shuffle))
        print(ROOT/'policy-audit-zh.md',ROOT/'policy-audit.json')


if __name__=='__main__':
    main()
