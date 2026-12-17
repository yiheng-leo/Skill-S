"""Inspect losses hidden behind portfolio improvements, using training records only."""
from pathlib import Path
from statistics import fmean
import json, itertools, collections
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FAMS=('tsp','cvrp','bp')
SEEDS=(301,302,303,401,402,403)
read=lambda path:json.loads(path.read_text())
def allpaths():
    return [s for s in SEEDS if all((ROOT/a/f'seed-{s}/final.json').exists() for a in ('free','neutral-skills'))]
def envelope(members,ids,sub):
    return [max(v) for v in zip(*(members[i][sub] for i in ids),strict=True)]
def net(delta):
    return {'gain':sum(max(x,0) for x in delta),'lost':sum(max(-x,0) for x in delta),
            'plus':sum(x>1e-9 for x in delta),'minus':sum(x< -1e-9 for x in delta)}
def evaluate():
    data={}
    sel=read(ROOT/'instances.json')['selection']
    assert len(sel)==36
    for arm in ('neutral-skills','free'):
        tracks={}
        for s in allpaths():
            state=read(ROOT/arm/f'seed-{s}/state.json')
            mem={m['id']:m for m in state['members']}
            assert len(state['rounds'])==6 and len(mem)==18
            timeline=[]
            for previous,now in zip(state['rounds'],state['rounds'][1:]):
                old,new=previous['retained'], now['retained']
                oldmap=envelope(mem,old,'selection'); newmap=envelope(mem,new,'selection')
                diff=[(b-a) for a,b in zip(oldmap,newmap)]
                assert abs(fmean(diff)-now['selection_mean']+previous['selection_mean'])<1e-8
                assert now['merit']>previous['merit']-1e-9
                operators=[mem[i]['operator'] for i in new if i not in old]
                timeline.append(dict(slot=now['slot'],generation=now['generation'],old=old,new=new,operators=operators,
                  change=fmean(diff),merit_delta=now['merit']-previous['merit'],**net(diff),
                  by_family={f:net([v for c,v in zip(sel,diff) if c['family']==f]) for f in FAMS}))
            tracks[s]=timeline
        data[arm]=tracks
    return data
def report(data):
    n=len(allpaths())
    assert n
    lines=['# 换掉一条 skill，多做好的题会不会被做坏的题抵消？','',
    '这里只看 36 道 selection 题。用同一道题、同一条 skill 的两次代码分数平均后，再在每个 set 里选分数最高的一条。每轮必须保留三条，旧成员沿用原来的代码和分数。我们算的是人员变动带来的变化。','',
    '已完成的两种 Skill-S 共同训练 seed 为 '+', '.join(map(str,allpaths()))+'。每个 seed 更新五轮。表中改善和损失分别累计每次替换的逐题上升分和下降分的绝对值，再除以 36 和训练次数。二者相减等于从起点到终点的平均变化。','',
    '| 版本 | 成员有变的轮数 | 同时有进有退 | 选题均分下降 | 带来的改善 | 丢掉的优势 | 净变化 |',
    '|---|---:|---:|---:|---:|---:|---:|']
    notes=[]
    for a,name in [('neutral-skills','结构化'),('free','全文重写')]:
        allrows=[(s,r) for s,rows in data[a].items() for r in rows]
        recs=[(s,r) for s,r in allrows if set(r['new'])!=set(r['old'])]
        g=sum(r['gain'] for _,r in recs)/36/n
        l=sum(r['lost'] for _,r in recs)/36/n
        assert abs(g-l-sum(r['change'] for _,r in allrows)/n)<1e-8
        lines.append(f"| {name} | {len(recs)}/{5*n} | {sum(r['plus']>0 and r['minus']>0 for _,r in recs)} | {sum(r['change'] < -1e-9 for _,r in recs)} | {g:.3f} | {l:.3f} | {g-l:+.3f} |")
        if recs:
            seed,t=max(recs,key=lambda u:u[1]['lost'])
            notes.append(f"**{name}版损失最大的一轮**在 seed {seed}、第 {t['generation']} 轮。{', '.join(t['old'])} 换成 {', '.join(t['new'])}。36 道题里，{t['plus']} 道上升，{t['minus']} 道下降。均分变化为 +{t['gain']/36:.3f} − {t['lost']/36:.3f} = {t['change']:+.3f}。实际用于留下成员的分数变化 {t['merit_delta']:+.3f}。")
    lines+=['','为什么 selection 均分可能下降？实际保留规则还同时看 84 道 design 题，给两次实现里较差的那次额外权重。两套分数并不相同。',*sum((['',x] for x in notes),[]),'',
       '灵感来自 [SkillGen 附录 C.9](https://arxiv.org/pdf/2605.10999#page=19) 的修复和退步分析。这里比较的是固定大小的两个 set 在连续分数上的变化。有时一次换两条，不能把净效果归给单个算子。这批题参与过选人，不能当独立测试。']
    (HERE/'turnover.md').write_text('\n'.join(lines)+'\n')
    (HERE/'turnover.json').write_text(json.dumps(data,indent=1))
    print('\n'.join(l for l in lines if l.startswith('|')))
if __name__=='__main__':report(evaluate())
