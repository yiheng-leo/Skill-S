"""Exploratory matched search check on frozen logs only. No inference or new calls.
Run python3 -B reading/equal_draws.py. One search = generate, revise, choose on design.
"""
import itertools, json, sys, os
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'): os.environ[k]='1'
import numpy as np
from replication_gap import read, transform, analyze, FAMILIES, ROOT, HERE
from statistics import fmean
from collections import defaultdict
import hashlib
def hashval(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def training(seed,method,skills):
    if method=='native':
        docs=[read(ROOT/'neutral-native'/f'seed-{seed}'/f'chain-{j}/final.json') for j in range(3)]
    elif method=='initial':
        docs=[read(ROOT/'records/fair-neutral-common'/str(seed)/'initial'/f'{j}.json') for j in range(3)]
    else:
        path=ROOT/('free' if method=='free' else 'neutral-skills')/f'seed-{seed}'
        if method=='individual':
            state=read(path/'state.json')
            byid={m['id']:m for m in state['members']}
            pool=[byid[k] for k in state['rounds'][-2]['retained']]+state['members'][-3:]
            docs=[next(m for m in pool if m['skill']==doc) for doc in skills]
        else:docs=read(path/'final.json')['docs']
    assert [m['skill'] for m in docs]==skills
    z=np.asarray([m['selection'] for m in docs],float)
    assert z.shape==(3,36) and np.isfinite(z).all()
    return z
def compare(x,global_idx,fam_idx):
    # Three cold-generation draws in each condition. The matched view averages
    # over runs 1,2,3. Cartesian is a sensitivity using the same 9 draws.
    assert x.shape[0:2]==(3,3)
    set_aligned=float(x.max(axis=0).mean())
    mixed=np.stack([x[[0,1,2],list(idx)].max(axis=0) for idx in itertools.product(range(3),repeat=3)])
    set_ind=float(mixed.mean())
    best_of_three=x.max(axis=1).mean(axis=1)
    single=float(best_of_three[global_idx]); by_fam=float(best_of_three[fam_idx])
    z=analyze(x)
    return {'abc':set_aligned,'aaa':single,'aaa_f':by_fam,
        'diff':set_aligned-single,'diff_family':set_aligned-by_fam,
        'cartesian_diff_family':set_ind-by_fam,
        'best_aaa_posthoc':float(best_of_three.max()),'vs_optimistic_aaa':set_aligned-float(best_of_three.max()),
        'U':z['oracle'],'UF':z['family'],'L':z['selected_new'],'LF':z['family_new'],
        'empirical_lower':z['selected_new']-z['family'],'empirical_upper':z['oracle']-z['family_new'],
        'new_code_gain':z['gain_new']}
def avg(vs):
    vs=list(vs)
    return {k:fmean(z[k] for z in vs) for k in vs[0]}
def compute():
    tr=read(ROOT/'instances.json')['selection']
    assert len(tr)==36
    results=defaultdict(dict)
    for base in (301,401):
        for exp in ('neutral','free'):
            path=ROOT/(exp+'-study')/f'cohort-{base}'
            if not (path/'results.json').exists():continue
            panel=read(path/('panel.json' if exp=='free' else 'instances.json'))
            saved=read(path/'scores.json'); frozen=read(path/'frozen.json')
            assert saved['signature']==frozen['signature'] and saved['panel_hash']==hashval(panel)
            for meth,byseed in saved['results'].items():
                for seed,rows in byseed.items():
                    texts=frozen['docs'][meth][seed]
                    z=training(seed,meth,texts)
                    g=int(np.argmax(z.mean(axis=1)))
                    ix={f:[j for j,c in enumerate(tr) if c['family']==f] for f in FAMILIES}
                    assert all(len(i)==12 for i in ix.values())
                    which={f:int(np.argmax(z[:,i].mean(axis=1))) for f,i in ix.items()}
                    assert all(hashval(texts[r['slot']])==r['skill_sha'] for r in rows)
                    x=transform(rows); families={}
                    for f in FAMILIES:
                        y=x[:,:,[i for i,c in enumerate(panel) if c['family']==f]]
                        assert y.shape==(3,3,40)
                        families[f]=compare(y,g,which[f])
                    scores=avg(families.values())
                    old=read(path/'results.json')['by_seed'][meth][seed]
                    assert abs(scores['U']-old['set'])<1e-9
                    results[meth][seed]=dict(global_slot=g,per_family_slot=which,score=scores,by_family=families)
    return results
def tests():
    flat=np.ones((3,3,3))
    assert compare(flat,0,1)['diff']==0
    spec=np.repeat(np.eye(3)[:,None,:],3,axis=1)
    assert np.isclose(compare(spec,0,1)['diff_family'],2/3)
    noise=spec.transpose(1,0,2)
    assert np.isclose(compare(noise,0,1)['diff_family'],-2/3)
def main():
    tests()
    data=compute()
    header=['# 三次机会怎样分配才有用？','',
        '这项补充分析用现有记录重算。每次机会都允许 agent 写一版、收到反馈后再改一版，再用 design 题挑好的一版。每道测试题都允许看结果后在三份程序里取最好的。分数越高越好。','',
        '- **ABC** 用最终 set 的 3 条 skill 各生成一次。在第 1、2、3 轮分别这样做，表里取三轮平均。每轮只从 3 份程序中挑。','- **AAA** 从最终 set 挑一条训练期间在 36 道 selection 题上平均最好者，让它独立生成 3 次。**按问题 AAA** 先在每个问题自己的 12 道 selection 题上选一条。并列取编号最小的。选择时看不到测试成绩。','- **差** 是 ABC 减按问题 AAA。正数说明在该对照下换 skill 有帮助。这里选的是 set 内成员，无法代表专门从头训练的单条最强方法。三次重复用的是同一批记录，不能当成额外独立训练。','',
        '| 方法 | 完整训练次数 | ABC | AAA | 按问题 AAA | 差 | 差为正的次数 |','|---|---:|---:|---:|---:|---:|---:|']
    names={'skills':'Skill-S 结构化','native':'SkillOpt','free':'Skill-S 全文重写','initial':'共同起点','individual':'最后按个人成绩选'}
    for m,runs in data.items():
        a=avg(x['score'] for x in runs.values())
        header.append(f"| {names[m]} | {len(runs)} | {a['abc']:.3f} | {a['aaa']:.3f} | {a['aaa_f']:.3f} | {a['diff_family']:+.3f} | {sum(x['score']['diff_family']>1e-9 for x in runs.values())} |")
    header+=['','**怎样和主表对照？** 主表对每条 skill 的三次结果先取平均，然后在三条均值中挑最好。这里同样只有三份代码可供挑选，但直接比较三份单次结果。两者回答不同问题。表中共同起点列的是独立重复次数，没有更新 skill。每条代码会用于同一问题的全部 40 道测试题。','',
    '按问题 AAA 甚至可以在知道所有测试结果后挑一条，再从它的三次里挑最优。这是刻意偏向 AAA 的补充上限，保存在 JSON 的 best_aaa_posthoc 中。另以每条 skill 随机选一次组成 27 种组合，取平均作敏感性分析，每种仍只试 3 次，保存在 cartesian_diff_family。','',
    '## 换代码后，逐题选 skill 的优势还在吗？','','先拿同一测试题上的两次结果选一条，再看第三次。这是在相同实例上检查赢家能否重复，部署前并不知道这两次的结果。下表的两列分别比较逐题选与每个问题固定选一条。','',
    '| 方法 | 同一批代码选和评 | 在另一次新代码上评 | 新代码 TSP | 新代码 CVRP | 新代码 bin packing |','|---|---:|---:|---:|---:|---:|']
    for m,runs in data.items():
        a=avg(x['score'] for x in runs.values())
        vals=[a['U']-a['UF'],a['new_code_gain']]+[fmean(x['by_family'][f]['new_code_gain'] for x in runs.values()) for f in FAMILIES]
        header.append('| '+names[m]+' | '+' | '.join(f'{v:+.3f}' for v in vals)+' |')
    header+=['','所有数字均来自已经完整落盘的组。每个分组共用一批题，bin packing 在序列结束后才知道用箱数。此处没有演示在线选 skill 的能力。JSON 中 empirical_lower 和 empirical_upper 对应英文研究笔记中的样本统计量，只有在期望意义上才有界，不能当作置信区间。']
    if data:
        (HERE/'equal-draws.json').write_text(json.dumps(data,indent=1))
        (HERE/'equal-draws.md').write_text('\n'.join(header)+'\n')
    print('\n'.join(s for s in header if s.startswith('|')))
if __name__=='__main__':main()
