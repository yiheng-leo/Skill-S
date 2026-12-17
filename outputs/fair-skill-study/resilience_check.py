"""Post hoc diagnostics. Use stored scores, no live calls."""
from pathlib import Path
from statistics import fmean
from itertools import combinations
from collections import Counter
from math import isclose
import json
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'resilience-study'
read=lambda p:json.loads(p.read_text())
def detail(scores):
    items={}
    for r in scores:items.setdefault(r['slot'],[]).append(r['scores'])
    assert len(items)==3 and all(len(v)==3 for v in items.values())
    means=[[fmean(c) for c in zip(*items[k],strict=True)] for k in range(3)]
    full,second,third=zip(*(sorted(row,reverse=True) for row in zip(*means,strict=True)))
    keep2=[fmean(map(max,zip(*pair,strict=True))) for pair in combinations(means,2)]
    assert isclose(fmean(keep2),(2*fmean(full)+fmean(second))/3,abs_tol=1e-8)
    def family(f):
        ix=slice(f*40,f*40+40)
        return fmean(full[ix])-max(fmean(v[ix]) for v in means)
    return dict(full=fmean(full),mean_pair=fmean(keep2),worst_pair=min(keep2),
        first_minus_second=fmean(full)-fmean(second),within=fmean(family(k) for k in range(3)))
def main():
    obj={};lines=['# 拿走一个成员后，还剩多少分？','','先在同样的 18 条训练记录里选三条。两种选法都不需要新候选。第一种按每题第一名的分数挑 set。第二种分别拿走 A、B、C，算剩下两条在每题的最佳分数，再取平均。假设三条分别得 10、7、1 分，拿走 A 后剩 7，拿走 B 或 C 后都剩 10，平均 9。这样有一条后备能接手的 set 会更有吸引力。','',
    '这是对已经看过的题做的补充分析。每一栏的测试分数都先在同一条文字内平均三次实现，随后每题挑最高。最差一对是去掉同一个成员后，在整批题上成绩最低的那一对。同行的“同问题内多得”是三条齐全时，逐题选比每个问题固定选一条多得的分数。两个新版本都移除了旧选择里的换程序项，并且能回头看所有提出过的文字。只有两个新版本之间的直接对比能单独检查保留后备成员的效果。','']
    for name,first,lab in [('forward',501,'逐行改的候选，501–603'),('mechanism',501,'整段改的候选，沿用 501–603'),('confirm',701,'整段改的候选，701–803')]:
        branch=OUT/name
        source=ROOT/('confirm-study' if name=='confirm' else 'forward-study')
        summary=read(branch/'comparison.json')
        old='mechanism' if name=='mechanism' else 'set'
        groups={'initial':'初始 set','native':'SkillOpt',old:'当时的 Skill-S','max_only':'回看所有候选，按第一名选','hold_one_out':'回看所有候选，轮流拿走一条选'}
        by={k:{} for k in groups};duplicates=0
        for b in (first,first+100):
            folder='cohort-'+str(b)
            raw=read(source/folder/'scores.json')['results']
            if name=='mechanism':raw.update(read(ROOT/'mechanism-study'/folder/'scores.json')['results'])
            raw.update(read(branch/folder/'scores.json')['results'])
            frozen=read(branch/folder/'frozen.json')['docs']
            duplicates+=sum(sorted(v)==sorted(frozen['max_only'][s]) for s,v in frozen['hold_one_out'].items())
            for arm,vals in by.items():
                for s,rows in raw[arm].items():
                    vals[s]=d=detail(rows)
                    for a,bkey in [('full','set'),('within','within')]:
                        assert isclose(d[a],summary['by_seed'][arm][s][bkey],abs_tol=1e-8)
        means={k:{t:fmean(r[t] for r in vals.values()) for t in next(iter(vals.values()))} for k,vals in by.items()}
        lines+=['## '+lab,'','| 方法 | 三条齐全 | 三对均分 | 最差一对 | 同问题内多得 |','|---|---:|---:|---:|---:|']
        for key,title in groups.items():
            lines.append('| '+title+' | '+' | '.join(f"{means[key][k]:.3f}" for k in ('full','mean_pair','worst_pair','within'))+' |')
        delta=summary['paired']['max_only']['set']
        lines+=['',f"两种新选法有 {duplicates}/6 次选出相同的三条文字。拿走一条选相对只看第一名，完整三条的测试均分相差 {delta['diff']:+.3f}，逐次为 "+'、'.join(f'{x:+.3f}' for x in delta['values'])+'。','']
        obj[name]=dict(means=means,by_seed=by,same_choices=duplicates)
    lines+=['## 和已有工作的关系','','[Bogunovic 等，ICML 2017，第 4 节和图 2](https://proceedings.mlr.press/v70/bogunovic17a/bogunovic17a.pdf#page=6) 研究删掉一部分成员后还能保留多少价值，考虑会刻意造成损失的删除。这里对三种删除方式取平均。选拔方案冻结后才查阅这篇相关工作。我们没有实现论文的分组算法，也没有沿用它的理论保证。','',
    '成员缺席、成员写出差的程序和多条 skill 真正互补是三个不同的问题。保留多个行为相似的强成员也可能让删除后的损失变小。因此要一起看三条齐全时的实际分数、同问题内多得的分数和换代码后的成绩。前两组用的是相同题目与训练编号，不能算作独立验证。','',
    '[原方案](plan.md) · [选择程序](../resilience.py) · [逐次数据](removal.json)']
    (OUT/'removal.json').write_text(json.dumps(obj,indent=2))
    (OUT/'removal.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':main()
