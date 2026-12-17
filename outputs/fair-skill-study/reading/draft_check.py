"""Audit saved two-draft searches on training cases only. Run python3 -B draft_check.py."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean, fmean

ROOT=Path(__file__).resolve().parents[1]
ARMS={'neutral-skills':'Skill-S 结构化','neutral-native':'SkillOpt','free':'Skill-S 自由文本'}
FAMILIES={'tsp':'TSP','cvrp':'CVRP','bp':'bin packing'}


def load(p):
    return json.loads(p.read_text())


def folder(arm,seed):
    return ROOT/arm/f'seed-{seed}'


def complete(seed):
    return (all((folder(a,seed)/'final.json').is_file() for a in ('free','neutral-skills'))
            and all((folder('neutral-native',seed)/f'chain-{i}'/'final.json').is_file() for i in range(3)))


def tags(arm,seed):
    p=folder(arm,seed)
    if arm=='neutral-native':
        # Every update has an opportunity, even when rejected, skipped or cached.
        for j in range(3):
            chain=p/f'chain-{j}'
            history=load(chain/'history.json')
            assert len(history)==12
            index={r['tag']:r['cache_tag'] for r in map(load,(chain/'members').glob('*.json'))}
            for step in history:
                logical=step['tag'] if step['stage']=='initial' else step['proposed_tag']
                if logical:
                    yield index[logical]
    else:
        state=load(p/'state.json')
        assert len(state['members'])==18 and len(state['history'])==36
        for i,m in enumerate(state['members']):
            assert len(m['tags'])==2
            for tag in m['tags']:
                if arm=='free' and i<3:
                    # Free shares both initial code draws with structured Skill-S.
                    tag=tag.replace('fair-free/','fair-neutral-skills/',1)
                yield tag


def metrics(records,f):
    counts=Counter()
    vectors=set()
    sources=set()
    for r in records:
        a,b=r['trials'][f]
        assert r['mode']=='sequential' and (a['iteration'],b['iteration'])==(1,2)
        x,y=a['design'],b['design']
        assert len(x)==len(y)==28
        ix,iy=x.count(-100),y.count(-100)
        j=int((-iy,mean(y))>(-ix,mean(x)))
        assert r['selected'][f]==1+j
        winner=(a,b)[j]
        best=winner['design']
        assert best==r['design'][list(FAMILIES).index(f)::3]
        assert r['sources'][f]==(winner['source'] if max(best)>-100 else '')
        counts['n']+=1
        counts['second']+=j
        counts['changed_but_equal']+=a['source']!=b['source'] and x==y
        counts['same_vector']+=x==y
        counts['equal_mean_only']+=x!=y and mean(x)==mean(y)
        counts['up']+=mean(y)>mean(x)
        counts['down']+=mean(y)<mean(x)
        counts['invalid_at_first']+=ix>0
        counts['rescued']+=ix>0 and iy==0
        counts['new_failure']+=ix==0 and iy>0
        counts['retained_gain']+=fmean(best)-fmean(x)
        if ix==0:
            counts['first_valid']+=1
            counts['valid_gain']+=fmean(best)-fmean(x)
        if -100 not in best:
            counts['valid']+=1
            vectors.add(tuple(best))
            sources.add(winner['source'])
    counts['vectors']=len(vectors)
    counts['texts']=len(sources)
    assert counts['up']+counts['down']+counts['same_vector']+counts['equal_mean_only']==counts['n']
    return counts


def main():
    seeds=[s for s in (301,302,303,401,402,403) if complete(s)]
    if not seeds:
        raise SystemExit('No complete paired training seed')
    refs={a:[tag for seed in seeds for tag in tags(a,seed)] for a in ARMS}
    by_arm={a:set(refs[a]) for a in ARMS}
    union=sorted(set.union(*by_arm.values()))
    cache={t:load(ROOT/'records'/(t+'.json')) for t in union}
    assert all(cache[t]['tag']==t for t in cache)
    groups={a:[cache[t] for t in sorted(ts)] for a,ts in by_arm.items()}
    groups['all']=list(cache.values())
    report={a:{f:metrics(rs,f) for f in FAMILIES} for a,rs in groups.items()}
    overall=sum(report['all'].values(),Counter())
    n=overall['n']
    def pct(x,d):
        return f'{x}/{d}（{x/d:.1%}）' if d else '无'
    lines=['# 改写一次 heuristic，能帮多少忙？','',
           f"三个方法都完成训练的 seed 有 {', '.join(map(str,seeds))}。按实际生成记录去重后，第二版被保留 {pct(overall['second'],n)}。"
           f"有 {overall['same_vector']} 次，两版在 28 道题上的得分逐题相同，其中 {overall['changed_but_equal']} 次代码文字发生了变化。第二版把 {overall['rescued']} 份有错误的第一版修到了 28 题全部有效。",'',
           '固定同一份 skill，agent 先写第一版，再看到第一版代码和成绩后改一次。每行的一个样本是同一个问题上的两版程序。先选失败题数更少的版本，失败数一样再比均分，仍相同则留第一版。失败计 −100。','',
           '|方法|问题|第二版均分升 / 降|28 题同分 / 仅均分相同|修好 / 第一版有错|新增错误|保留第二版|不同分数向量 / 不同代码|',
           '|---|---|---:|---:|---:|---:|---:|---:|']
    for a,name in ARMS.items():
        for f,label in FAMILIES.items():
            z=report[a][f]
            lines.append(f"|{name}|{label}|{z['up']} / {z['down']}|{z['same_vector']} / {z['equal_mean_only']}|"
                         f"{z['rescued']} / {z['invalid_at_first']}|{z['new_failure']}|{pct(z['second'],z['n'])}|{z['vectors']} / {z['texts']}|")
    lines+=['','“修好”指原来至少一题无效，改写后 28 题全部有效。“新增错误”指第一版全部有效，第二版至少一题无效。末列只统计最后留下且全部有效的程序。把每个程序的 28 个分数按原顺序排成一行，数一数有几种不同的行。','']
    for f,label in FAMILIES.items():
        r=report['all'][f]
        valid=f"{r['valid_gain']/r['first_valid']:+.3f}" if r['first_valid'] else '无数据'
        lines.append(f"- {label} 合并去重后，{r['valid']} 份有效保留记录含 {r['texts']} 种代码、{r['vectors']} 种分数向量。保留较优版本比只用第一版平均变化 {r['retained_gain']/r['n']:+.3f} 分。只看第一版已全部有效的 {r['first_valid']} 对，变化为 {valid} 分。")
    lines+=['','相同成绩可能来自不同决策，尤其当 bin packing 只看用了几个箱子。代码种类多、分数种类少，只提示这 28 道题能区分的行为有限。这些都是训练成绩，无法判断第三版会怎样。','',
            '每个方法在自己的表内按生成记录编号去重。三个方法都复用初始 skill 的第一份实现，两个 Skill-S 版本还共用初始的第二份实现。独立重新请求即使返回相同代码，也算两次生成。同一次搜索中，第二次请求看过第一版代码和反馈。',
            '']
    for a,title in ARMS.items():
        lines.append(f"- {title} 的 {36*len(seeds)} 次预算中，{36*len(seeds)-len(refs[a])} 次无候选记录，{len(refs[a])-len(by_arm[a])} 次重复引用。每个问题实际分析 {len(by_arm[a])} 对。")
    lines+=['',f'三个方法合并后每个问题有 {len(union)} 对。未调用模型，未使用 selection 或 test 成绩。可运行 `python3 -B draft_check.py` 更新。']
    target=Path(__file__).with_name('draft-check.md')
    target.write_text('\n'.join(lines)+'\n')
    print(target)


if __name__=='__main__':
    main()
