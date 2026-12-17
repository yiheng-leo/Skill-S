"""Mechanism probe, separate from trained methods. No requests or model-generated code."""
from pathlib import Path
import json,hashlib,sys,fcntl,shutil
from datetime import datetime
from statistics import fmean
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(Path(__file__).resolve().parents[3] / 'src'))
from skill_s import benchmarks as bm,evaluation as ev
def gap(x,bins):
    if len(bins)==1:return [0]
    def key(i):
        z=list(bins);z[i]-=x;z.append(0);z.sort()
        return (max(b-a for a,b in zip(z,z[1:])),bins[i]-x,i)
    a=min(range(len(bins)-1),key=key)
    return [int(j==a) for j in range(len(bins))]
def reserve(x,bins):
    # For sizes just above one third but below half, retain spaces fitting
    # one future item larger than a half. Isolated, hand-written stress control.
    c=bins[-1]
    return [-2*c if 3*x>c and 2*x<c and 2*b>c and 3*b<2*c else -b for b in bins]
def run(c):
    vals=[]
    for func in [ev.best_fit,gap,reserve]:
        if shutil.disk_usage(ROOT).free<=40*2**30 or datetime.now().date().isoformat()=='2026-12-13' and (datetime.now().hour,datetime.now().minute)>=(6,28):
            raise RuntimeError('cutoff')
        memo=[]
        cost=ev.objective(c,func,record=memo)
        assert ev.replay_cost(c,memo)==cost
        vals.append(cost)
    return vals
def mk(n,scale,j):
    sig=f'packing-diagnostic-1213-{n}-{scale}-{j}'.encode()
    seed=int(hashlib.sha256(sig).hexdigest()[:12],16)
    return bm.bin_packing(n,seed=seed,capacity=100,shape=3.0,scale=scale)
def summarize(v,i):
    changes=[100*(x[0]/x[i]-1) for x in v]
    return [sum(t>0 for t in changes),sum(t==0 for t in changes),sum(t<0 for t in changes),fmean(changes),fmean(max(t,0) for t in changes)]
def main():
    d=json.loads((ROOT/'instances.json').read_text())
    rows={}
    for split in ('design','selection'):
        rows[split]=[run(c) for c in d[split] if c['family']=='bp']
    assert sum(t[0] for t in rows['design'])==676
    for scale in [32,58]:
        for n in (40,64,200):
            rows[f'{n} 件，尺度 {scale}']=[run(mk(n,scale,j)) for j in range(32)]
    mechanisms=[]
    for scale in [32,58]:
        for n in (40,64,200):
            for j in range(32):
                c=mk(n,scale,j)
                steps=[]
                def observe(x,bins):
                    tight=ev.best_fit(x,bins)
                    ix=lambda scores:max(range(len(scores)),key=scores.__getitem__)
                    assert bins[-1]==100
                    steps.append((len(set(bins[:-1]))>=2, bins[ix(tight)]!=bins[ix(gap(x,bins))], bins[ix(tight)]!=bins[ix(reserve(x,bins))]))
                    return tight
                ev.objective(c,observe)
                switched=[any(col) for col in zip(*steps)]
                assert not switched[1] or switched[0]
                costs=rows[f'{n} 件，尺度 {scale}'][j]
                assert switched[1] or costs[0]==costs[1]
                assert switched[2] or costs[0]==costs[2]
                mechanisms.append(dict(scale=scale,n=n,seed=c['seed'],diff=switched))
    toy=[]
    for size in range(34,50):
        for future in [size,100-size]:
            c=dict(family='bp',capacity=100,items=[size]*20+[future]*20)
            toy.append([size,future,*run(c)])
    assert all((b,g,h)==((20,20,40) if s==u else (30,30,20)) for s,u,b,g,h in toy)
    lines=['# bin packing 的两条规则，真的会给出不同结果吗？','',
    '把结构化 skill 里允许选的两条规则，直接按伪代码手写成确定的函数，再交给项目自己的 evaluator。这样能排除 agent 偶尔偏离文字的影响。没有调用模型，没有读两批正式测试题，也没有把下方控制例子加进训练。这是任务设计检查。','',
    '- **tight** 选放完后空位最少的箱子，与参考 Best Fit 一样。','- **gap** 在所有能放下的旧箱里挨个假设放入，保留一个空箱和 0 作边界。给剩余空间排序，选相邻差距最大值最小的方案。','- **reserve** 是另写的对照。当前物品大于箱子的三分之一、小于一半时，优先保留仍有一半到三分之二空位的箱子，必要时可新开。其余情况用 Best Fit。只看当前物品和可放的箱子。','',
    '下表是另外两条分别和 tight 比。输赢按最后箱数判断，越少越好。分数为 100 ×（Best Fit 箱数 / 该规则箱数 − 1）。最后一列在已知结果后，逐条序列可以退回 Best Fit。','',
    '| 样本 | 规则 | 胜 / 平 / 负 | 单独用的均分 | 与 tight 搭配的均分 |','|---|---|---:|---:|---:|']
    for key,r in rows.items():
        for i,name in [(1,'gap'),(2,'reserve')]:
            a,b,c,u,v=summarize(r,i)
            lines.append(f'| {key} | {name} | {a} / {b} / {c} | {u:+.3f} | {v:+.3f} |')
    summary=[]
    for scale in [32,58]:
        data=[z['diff'] for z in mechanisms if z['scale']==scale]
        a,b,d=map(sum,zip(*data))
        summary.append(f'| {scale} | {len(data)} | {a} | {b} | {d} |')
    lines+=['','前两组是本次训练的 28 道 design 题与 12 道 selection 题。其余每组 32 条新序列，Weibull 形状固定为 3，容量 100。题目事先按序号确定，没有筛选。三条函数只代表三种具体实现，无法断定所有 skill 的可达上限。','',
     '## 分数一样，做法也一样吗？','',
    '沿着 Best Fit 的实际装法走。逐步问另外两条规则在完全相同的剩余容量下会做什么，比较所选箱子的剩余容量。同容量的两个旧箱可以互换。只要有一步不同，就把这条序列算一次。','',
    '| 尺度 | 序列数 | 曾能选两种不同空位的旧箱 | gap 做过不同决定 | reserve 做过不同决定 |','|---|---:|---:|---:|---:|']+summary+['',
    '如果两个规则始终选同样大小的空位，它们最后一定用相同箱数。反过来，作过不同决定也可能得到相同箱数。','',
    '## 同样的前半段，为什么后面会反转？','',
     '先连续来 20 件大小为 40 的物品。两种可能的后半段都长 20 件。','',
     '| 后半段 | tight 箱数 | gap 箱数 | reserve 箱数 |','|---|---:|---:|---:|','| 仍是 40 | 20 | 20 | 40 |','| 全是 60 | 30 | 30 | 20 |','',
     '对前半段的每件大小从 34 到 49 都各试了一遍，后半段取相同大小或刚好互补的大小。32 个例子均符合表中箱数。这个反转是按规则构造出来的，不能作为 Skill-S 胜过 SkillOpt 的实验证据。它能检查 evaluator 是否允许两类行为。因为两类序列前半段完全相同，agent 当时没有足够的信息判断未来属于哪一类。','',
     '下一次若拓宽动作空间，应给所有方法相同的开箱权限与反馈，分开报告单独使用和事后挑选。刻意构造的数据仅作机制检查，不能代替正常分布上的比较。','',
     '脚本 [packing_rules.py](packing_rules.py) 记录了种子、规则及重放检查。原始箱数见 [packing-rules.json](packing-rules.json)。']
    (HERE/'packing-rules.md').write_text('\n'.join(lines)+'\n')
    (HERE/'packing-rules.json').write_text(json.dumps(dict(fields=['tight','gap','reserve'],sequences=rows,first_divergence=mechanisms,toy_fields=['x','future','tight','gap','reserve'],toy=toy),ensure_ascii=False))
    print('\n'.join(line for line in lines if line.startswith('|')))
if __name__=='__main__':
    with (ROOT/'locks'/'cpu').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        main()
