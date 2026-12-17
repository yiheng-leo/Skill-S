"""Historical policy fit from *training* implementations. No observations from regenerated code for selecting a slot."""
from equal_draws import np,read,training,ROOT,HERE,FAMILIES,hashval,transform
from statistics import fmean
from collections import defaultdict
import json
METHODS={'initial':'共同起点','native':'SkillOpt','skills':'Skill-S 结构化','individual':'最后按个人选','free':'Skill-S 全文重写'}
def key(case,mode):
    f=case['family']
    size=len(case['items']) if f=='bp' else len(case['coordinates'])-int(f=='cvrp')
    return ('all',f,case['group'],size)[:mode]
def fit(rows,z,mode):
    assert z.shape==(3,36) and len(rows)==36 and np.isfinite(z).all()
    bins=defaultdict(list)
    for j,x in enumerate(rows):bins[key(x,mode)].append(j)
    assert len(bins)==[1,3,6,12][mode-1]
    assert all(len(js)*len(bins)==36 for js in bins.values())
    return {k:int(np.argmax(z[:,v].mean(1))) for k,v in bins.items()}
def run():
    rows=read(ROOT/'instances.json')['selection']
    out=defaultdict(dict)
    for group in (301,401):
        for folder,methods in [('neutral',list(METHODS)[:-1]),('free',['free'])]:
            p=ROOT/(folder+'-study')/f'cohort-{group}'
            if not (p/'results.json').exists():continue
            frozen=read(p/'frozen.json')
            policies={}
            for m in methods:
                for seed,docs in frozen['docs'][m].items():
                    z=training(seed,m,docs)
                    policies[m,seed]=[fit(rows,z,k) for k in (1,2,3,4)]
            panel=read(p/('panel.json' if folder=='free' else 'instances.json'))
            saved=read(p/'scores.json')
            assert hashval(panel)==saved['panel_hash'] and frozen['signature']==saved['signature']
            for (m,seed),tabs in policies.items():
                decided=[[tab[key(row,k)] for row in panel] for k,tab in enumerate(tabs,1)]
                x=transform(saved['results'][m][seed]).mean(1)
                values=[x[choice,np.arange(120)] for choice in decided]+[x.max(0)]
                z={}
                for name,v in zip(('global','family','group','size','oracle'),values):
                    z[name]=dict(score=float(v.mean()),by_family={f:float(v[[j for j,r in enumerate(panel) if r['family']==f]].mean()) for f in FAMILIES})
                assert abs(z['oracle']['score']-read(p/'results.json')['by_seed'][m][seed]['set'])<1e-9
                out[m][seed]=dict(rules=[[[k,t] for k,t in tab.items()] for tab in tabs],policies=z)
    return out
def main():
    out=run()
    lines=['# 先选文字，再让 agent 写代码，结果会怎样？','',
      '这里只用训练时期的 36 道 selection 题，按原始平均分挑最终 set 里的一条 skill。并列取槽位更靠前者。固定好选择规则，再查已经存好的三次新实现成绩。测试时即使实现失败也不换人。这是事后从日志估计一种固定策略，没有让 agent 现场检索，也没有重新训练。','',
      '每种办法都对最终同一批文字做比较。Skill-S 的 selection 分数平均两个训练实现，SkillOpt 每条链使用一次，初始版取双方共享的第一次。逐题挑最好的一列是主表，其余列提前决定用哪一条。','',
      '| 方法 | 完整 seed | 永远同一条 | 按问题选 | 再按题型选 | 再细分大小 | 看完结果逐题挑 |','|---|---:|---:|---:|---:|---:|---:|']
    for m,records in out.items():
        line=[fmean(r['policies'][k]['score'] for r in records.values()) for k in ('global','family','group','size','oracle')]
        lines.append(f'| {METHODS[m]} | {len(records)} | '+' | '.join(f'{v:.3f}' for v in line)+' |')
    lines+=['','按问题选每次依据 12 道旧题。再按题型选时每个格子只有 6 道旧题。再细分大小时只有 3 道。使用越细的已知标签不保证越好。online bin packing 接口在开始时看不到未来物品的分布和总长度，后两种必须事先得到这些额外标签，只作为信息上限的参考。','',
      '和 policy-audit-zh.md 的区别是选人的时间。那份报告先生成新程序，再拿它们重做 selection 题，最后决定用哪份程序。这里完全不使用新程序在旧题上的表现，因此在逻辑上可以先选文字再写代码。','',
      '提前选一条所需的程序数较少。这里比较怎样选，未把节省下来的机会转给选中者。相同的三次机会怎么花见 [第三次机会](third-slot.md)。不同批次须按相同 seed 比较。','',
      '脚本 [train_choice.py](train_choice.py) · [每个问题和每次训练的选择](train-choice.json)']
    (HERE/'train-choice.md').write_text('\n'.join(lines)+'\n')
    (HERE/'train-choice.json').write_text(json.dumps(out,indent=1))
    print('\n'.join(x for x in lines if x.startswith('|')))
if __name__=='__main__':main()
