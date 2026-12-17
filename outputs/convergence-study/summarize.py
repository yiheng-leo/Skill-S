"""Calculate case-wise, family-wise, and paired between-seed summaries after the freeze."""
import csv
import json
import math
from statistics import mean
from pathlib import Path
from itertools import accumulate
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parent
load=lambda p:json.loads(p.read_text())
def tab(head,rows):
    def fmt(x):return f'{x:+.2f}' if isinstance(x,float) else str(x)
    return '\n'.join(['| '+' | '.join(head)+' |','|'+'|'.join(['---']*len(head))+'|']+['| '+' | '.join(fmt(x) for x in row)+' |' for row in rows])
def avg(rows,k):return mean(x[k] for x in rows)
def dump(p,rows):
    with (ROOT/p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def report():
    curves=load(ROOT/'curves.json')
    seeds=(42,43,44)
    flat=[];lines=['# 这次 Skill-S 学到了什么','',
    '我们从同样的三条英文 skill 出发。第一条看眼前代价，第二条保留后续选择，第三条尝试把东西组合得紧凑。每一条都可以指导 TSP、车辆送货和在线装箱。每个问题都用 8 道题写程序、12 道题挑 skill，最后还有 24 道新题。三个问题一共 132 道题。','',
    '举个例子。给 agent 一条 skill，让它写一个选择下座城市的 Python 函数。在 8 张 TSP 地图上跑一遍，把反馈给 agent 写第二稿。在可运行的稿件中按这 8 张图上的成绩挑一份。对送货和装箱也各做一次。一条 skill 由此得到三个程序。实际挑选先看无效解数量，再看平均分。','',
    '每组保留三个 skill。Skill-S 用 CS 尝试补上目前组合的弱点，用 LS 修改已有 skill 的具体做法。SkillOpt 的三条 skill 各自用微软的原版快速更新流程修改和选优。固定文字对照则永远用原来三段话，只重新生成程序。这三种方法都用相同的初始代码、实例和测试时的三选一机会。','',
    '## 一、训练曲线','',
    '从 3 条初始 skill 出发，随后每轮有 3 个候选位置，6 轮后一共有 21 个位置。横轴是候选机会，遇到重复文字时，SkillOpt 可以复用评估。左图记录曾看到的最好组合，这条线按定义不会下降。右图记录这一轮实际留下的组合，可以下降。阴影是三次训练之间的一个样本标准差。分数以固定参考程序为 0，越高越好。','',
    '![训练曲线](outer-search.png)','', '![三次训练各自的曲线](seeds.png)','']
    curve_summary=[]
    for m,runs in curves.items():
        start=[];end=[];late=[];flags=[]
        for s in seeds:
            c=runs[str(s)];b=list(accumulate(c,max))
            start.append(b[0]);end.append(b[-1]);late.append(b[-1]-b[-3])
            flags.append(b[-1]-b[-3]<0.5 and b[-1]-b[0]>=.5)
            for i,(v,w) in enumerate(zip(c,b)):flat.append(dict(method=m,seed=s,round=i,slots=3*i+3,current=v,best=w))
        curve_summary.append([m,mean(start),mean(end),mean(late),f'{sum(flags)}/3'])
    lines.extend([tab(['方法','初始','最好组合','最后两轮总增益','先升后平的次数'],curve_summary),'','判定方式在训练之前写好：相对初始提高至少 0.5 分，且最后两轮累计提高不到 0.5 分，才记作一次「先升后平」。这只描述本次预算内的曲线。','',
    '## 二、固定文字，多试几次程序有没有用','',
    '下图一条线对应一段固定的初始 skill。每次从头开始，针对每个问题写两稿，按设计题挑一稿。重复七次后，每个问题一共采样 14 稿。纵轴是迄今观察到的最高选择集平均分，三类问题取等权平均。如果这条线也上升，只改变程序就能产生部分“训练进步”。','',
    '![固定 skill 的内层曲线](inner-search.png)','', '## 三、72 道新题上的结果','',
    '先在选择集上确定哪一轮的一整组 skill 最好，再打开新题。每道题让三条 skill 对应的程序去做，取效果最好的一份，因此这是知道三个结果后的上限。如果要求 agent 事前自己挑 skill，还需要额外测试。每个指标先在同一次训练的 72 题上计算，再对三次训练取平均。','',
    '「互补增益」的算法很简单。例如某一条单独用在全部新题上，最高平均分是 2，允许每道题在三条中选最好后得到 5，则增益为 3。一个组合也可能因为单条较弱而增益较大，所以把单条与组合成绩一起看。',''])
    metrics_rows=[];pairs=[]
    for view,title in [('frozen','保留训练中选出的程序'),('fresh','保留 skill 文字，让 agent 重新写程序')]:
        lines+=['### '+title,'']
        table=[]
        for m in curves:
            samples=[]
            for s in seeds:
                d=load(ROOT/'readout'/f'{m.replace(" ","-")}-{s}.json')[view]
                samples.append(d);metrics_rows.append(dict(view=view,method=m,seed=s,**{k:d[k] for k in ('mean','best_single','complement','weakest')},**dict(zip(['tsp','cvrp','bp'],d['family']))))
            table.append([m,*[avg(samples,k) for k in ('mean','best_single','complement','weakest')],*[mean(r['family'][j] for r in samples) for j in range(3)]])
        lines +=[tab(['方法','三选一','固定最强一条','互补增益','最弱15题','TSP','CVRP','装箱'],table),'']
        diffs=[]
        for s in seeds:
            a,b=[load(ROOT/'readout'/f'{m}-{s}.json')[view] for m in ['Skill-S','SkillOpt']]
            diffs.append([s,*[a[k]-b[k] for k in ('mean','complement','weakest')]])
        lines +=[tab(['训练种子','Skill-S 减 SkillOpt，平均分差','互补增益差','最弱题分差'],diffs),'']
    dump('outer-curve.csv',flat);dump('test-metrics.csv',metrics_rows)
    lines+=['## 四、两种方法花了多少','',
    '下表按真实返回统计。initial 是三方共用的一次初始评估；各方法单独计算预算时都应加上这部分。readout 是保留 skill 后重新写程序。复用相同文本的再执行会降低实际调用数。','']
    usage=defaultdict(Counter)
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        d=json.loads(line);group=d['path'].split('/')[1]
        if group=='initial' and any(f'/{s}/' in d['path'] for s in (17,18)):group='development'
        if group=='skills' and any(f'/{s}-' in d['path'] for s in (17,18)):group='development'
        usage[group].update(calls=1,prompt=d['input_tokens'],output=d['output_tokens'])
    lines.extend([tab(['调用分组','返回数','输入 token','输出 token'],[[g,d['calls'],d['prompt'],d['output']] for g,d in sorted(usage.items())]),'',
    '本研究调用微软仓库的原生 SkillOpt trainer，加入新的三个问题作为环境。主对照运行快速更新部分，关闭 epoch 间的 slow/meta 更新；这些设置、原论文基准和完整训练预算有差别。具体实现见 [SkillOpt 配置说明](opt/METHOD.md) 和 [SkillOpt 原文](https://arxiv.org/abs/2605.23904)。',''])
    (ROOT/'results.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':report()
