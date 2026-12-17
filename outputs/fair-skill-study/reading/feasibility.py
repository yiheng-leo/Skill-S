"""Audit training-time deployability without changing any selection or candidate."""
from turnover import ROOT,read,HERE,FAMS,allpaths
import json,itertools
from statistics import fmean
def score(team):
    return fmean(fmean(max(row) for row in zip(*(m[k] for m in team))) for k in ('robust_d','robust_s'))
def assess(m):
    tags=[t.replace('fair-free/','fair-neutral-skills/',1) if m['id'] in ('s01','s02','s03') else t for t in m['tags']]
    r=[read(ROOT/'records'/(tag+'.json')) for tag in tags]
    assert all(t['skill']==m['skill'] for t in r)
    err={f:[sum(v<=-100 for v in t['design'][i::3]) for t in r] for i,f in enumerate(FAMS)}
    return dict(errors=err,complete_loss=[f for f,vs in err.items() if min(vs)==28],
       twice_bad=[f for f,vs in err.items() if min(vs)>0],failed=[f for f,vs in err.items() if max(vs)>0])
def audit(arm,s):
    state=read(ROOT/arm/f'seed-{s}/state.json')
    mem=state['members'];byid={m['id']:m for m in mem}
    stats={m['id']:assess(m) for m in mem}
    snapshots=[]
    for last,curr in zip(state['rounds'],state['rounds'][1:]):
        g=curr['generation']
        old=[byid[k] for k in last['retained']]
        short={}
        for m in old+mem[g*3:g*3+3]:
            short.setdefault(m['skill'],m)
        pool=list(short.values())
        allteams=list(itertools.combinations(pool,3))
        orig=[byid[k] for k in curr['retained']]
        assert abs(max(map(score,allteams))-score(orig))<1e-8
        row=dict(g=g,selected=curr['retained'],criterion=score(orig))
        for key in ('complete_loss','twice_bad','failed'):
            eligible=[t for t in allteams if not any(stats[m['id']][key] for m in t)]
            best=max(eligible,key=lambda t:(score(t),fmean(v['individual'] for v in t))) if eligible else None
            row[key]=dict(affected=[m['id'] for m in orig if stats[m['id']][key]],
                   delta=score(best)-score(orig) if best else None,alternative=[v['id'] for v in best] if best else None)
        snapshots.append(row)
    summary={}
    for op in ('CS','LS','all'):
        subset=[m for m in mem[3:] if op=='all' or m['operator']==op]
        summary[op]=dict(proposed=len(subset),**{k:sum(bool(stats[m['id']][k]) for m in subset) for k in ('complete_loss','twice_bad','failed')})
    return dict(snapshots=snapshots,stats=stats,summary=summary)
def main():
    out={m:{seed:audit(m,seed) for seed in allpaths()} for m in ('neutral-skills','free')}
    lines=['# 为什么一条根本跑不通的 skill 还能进最终 set？','',
    '**同一道题取最好的分数，会把某个成员的失败遮住。** 这个机制能保留专长，也可能让生成程序很不稳定的成员一直留下。下面只读 design 和 selection，完全保留原始选择。','',
    '## 一条真实的 CS 提案','',
    '在结构化版的 seed 302，第二轮 CS 写出了 s08。它要求试选城市 k 后，再看从 k 到另一个待访问城市的最近距离。只剩 k 自己时，就没有「另一个城市」。文字说空时按 0 处理，公式却要求从一个空列表取最小值。CVRP 的提前分支还引用了尚未建立的待选列表。','',
    'TSP 的两次训练都在改写后修好了空列表错误，两份程序在 design 题上均分均约 8.94。CVRP 两次从头写，初稿和修改稿全部出错，两次都是 −100。其他成员能替它覆盖 CVRP，因此它仍留到了最后。脚本核对了最终保留的 ID、训练分数和两次失败。','',
    '## 出现得多不多？','',
    '按候选位置计，包含重复文本。每个位置有两个从头生成的机会，每次在一个问题上都写两版，用 28 道 design 题选较好的一版。下表三列从宽到严。','',
    '| 训练方式 | 算子 | 提案数 | 至少一份保留代码出过错 | 有问题两次都出过错 | 有问题两次都 28 题全错 |','|---|---|---:|---:|---:|---:|']
    m=read(ROOT/'neutral-skills/seed-302/final.json')['docs'][2]
    assert m['id']=='s08' and m['operator']=='CS' and m['means']['cvrp']==[-100.,-100.] and m['means']['tsp']==[8.939,8.939]
    for tag in m['tags']:
        t=read(ROOT/'records'/(tag+'.json'))['trials']
        assert t['tsp'][0]['error'] and not t['tsp'][1]['error'] and all('min()' in trial['error'] for trial in t['cvrp'])
    for arm,title in [('neutral-skills','结构化'),('free','全文重写')]:
        for op in ('CS','LS','all'):
            sums=[sum(d['summary'][op][k] for d in out[arm].values()) for k in ('proposed','failed','twice_bad','complete_loss')]
            lines.append(f"| {title} | {op if op!='all' else '合计'} | "+' | '.join(map(str,sums))+' |')
    lines+=['','## 如果规定至少要在每个问题上跑通过一次','',
    '每次拿真实旧成员和真实提案重新挑三个。只在这一轮排除有问题两次都 28 题全错的成员，其他分数和规则照旧。若连三条都凑不齐，记为无法组成。不同轮可能是同一条反复留任。','',
    '| 方式 | seed | 受影响的轮数 / 5 | 无法组成 / 5 | 最后原成员 | 最后一轮换成 | 最后一轮训练目标变化 |','|---|---:|---:|---:|---|---|---:|']
    for arm,title in [('neutral-skills','结构化'),('free','全文重写')]:
        for seed,d in out[arm].items():
            rows=d['snapshots'];flags=[v['complete_loss'] for v in rows];q=flags[-1];delta=q['delta']
            lines.append(f"| {title} | {seed} | {sum(bool(v['affected']) for v in flags)} | {sum(v['alternative'] is None for v in flags)} | {', '.join(rows[-1]['selected'])} | {', '.join(q['alternative'] or []) or '不足三条'} | "+('无' if delta is None else f'{delta:+.4f}')+' |')
    lines+=['','原选择按训练目标挑了最高组合，增加限制后该分数只能相同或下降。这里保留了真实的后续提案。真正重训会改变后续父代和新提案，无法从本表推断测试均分会不会提高。','',
    '更有针对性的改进是让 CS 继续提出可跨问题的规则，再自动检查剩一个候选、容量刚好用尽、没有可用旧箱等边界。把错误定位回文字，让同一 agent 在原有提案预算中自行修复。单独追踪程序无效和有效但较差，避免把一种合理的专长也筛掉。','',
    '复算见 [feasibility.py](feasibility.py)，[原始计数](feasibility.json) 还保存了另两档检查。']
    (HERE/'feasibility.md').write_text('\n'.join(lines)+'\n')
    (HERE/'feasibility.json').write_text(json.dumps(out,indent=1))
    print('\n'.join(l for l in lines if l.startswith('|')))
if __name__=='__main__':main()
