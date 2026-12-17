"""Reader-facing research summary with matched opportunity results and repeated-code readout."""
import statistics as st
from itertools import accumulate
from pathlib import Path
from readout import ROOT,load,SEEDS
from summarize import tab
def avg(rows,k):return st.mean(x[k] for x in rows)
def records(m,v):
    if v=='rep':return [load(ROOT/'repeated'/f'{m}-{s}.json')['metrics'] for s in SEEDS]
    filename=m.replace(' ','-')
    return [load(ROOT/'readout'/f'{filename}-{s}.json')[v] for s in SEEDS]
def run():
    mod={'Skill-S':'Skill-S','SkillOpt-paper':'SkillOpt 论文式更新','SkillOpt':'SkillOpt 快速更新','Fixed text':'固定三段文字'}
    curves=load(ROOT/'curves.json')
    curves['SkillOpt-paper']={str(s):load(ROOT/'opt-full'/f'seed-{s}'/'frozen.json')['21']['scores'] for s in SEEDS}
    if (ROOT/'rich-freeze.json').exists():
        mod={'Skill-S':'Skill-S 原版','Skill-S-rich':'Skill-S 具体反馈',**{k:v for k,v in mod.items() if k!='Skill-S'}}
        curves['Skill-S-rich']={str(s):[h['selection_mean'] for h in load(ROOT/'skills'/f'{s}-sequential-tracefeedback.json')['history'] if h['slot']==2] for s in SEEDS}
    cv=[]
    for m,nm in mod.items():
        init=[];final=[];delta=[];flat=0
        for s in SEEDS:
            b=list(accumulate(curves[m][str(s)],max))
            init.append(b[0]);final.append(b[-1]);delta.append(b[-1]-b[-3]);flat+=(b[-1]-b[-3]<.5 and b[-1]-b[0]>=.5)
        cv.append([nm,st.mean(init),st.mean(final),st.mean(delta),f'{flat}/3'])
    lines=['# Skill-S 训练记录：曲线何时变平，三条 skill 能否互补？','',
    '## 我们到底训练了什么？','',
    '一条 skill 是给 agent 的一段做题建议。例如“现在两个选择差不多时，看哪一个能给下一步多留一个可行选项”。三段建议组成一组。每段建议都能用于 TSP、CVRP 和装箱。agent 根据建议，为每个问题写两版 Python，用训练题挑一版。Skill-S 的外层再决定保留哪三段建议。','',
    '每个问题有 8 道训练题用来写程序，另有 12 道题用来挑 skill 组合。最后才打开每类 24 道新题，共 72 道。这些新题沿用相同生成规则，覆盖两种规模和两类实例。三次训练用相同题目、不同模型采样种子。','',
    '## 1．训练曲线','', '横轴从 3 开始，因为一开始就有 3 条 skill。每轮再给 3 次提出候选的机会。纵轴是每道选择题用三条里效果最好的程序，然后对 36 题取平均。0 分表示和参考算法一样；分数越高越好。','',
    '![外层训练曲线](outer-search.png)','',
    tab(['方法','共同起点','21 个位置内最好分数','最后两轮累计提升','先升后平'],cv),'',
    '左图记下见过的最高分，右图显示当轮实际留下的三条。左图即使候选变差也会保持水平。我们把“先升后平”事先定为至少比起点高 0.5 分，而且最后两轮累计提升不到 0.5 分。它描述这段训练记录。','',
    '![各次训练](seeds.png)','', '## 2．到了新题上，谁更好？','',
    '在选择集上先定好每个方法提交哪一组三条。看下表时先读“三选一”，再读“互补增益”。例如最强的一条平均得 2 分，逐题从三条里选最高能得到 5 分，则增益为 3 分。即使两组都有相同增益，平均成绩也可能很不一样。实际使用时选择器能否提前挑中最好的一条，还需要另测。','']
    for v,title in [('frozen','保留训练中找到的程序'),('fresh','让 agent 根据保留的文字重新写一遍'),('rep','让 agent 根据相同文字独立写三遍')]:
        table=[]
        for m,nm in mod.items():
            rs=records(m,v)
            table.append([nm,*[avg(rs,k) for k in ('mean','best_single','complement','weakest')],*[st.mean(r['family'][i] for r in rs) for i in range(3)]])
        lines+=['### '+title,'']
        if v=='rep': lines+=['这一项最贴近“学到的文字本身好不好”。每条 skill 在同一道题上先取三次生成程序的平均成绩，再在三条 skill 中选最好的一条。','']
        lines.extend([tab(['方法','三选一','最强一条','互补增益','最弱15题','TSP','CVRP','装箱'],table),''])
    lines+=['相同种子下，两种方法的实测差（Skill-S 减论文式 SkillOpt，三次生成后再取最好）：','',tab(['训练种子','三选一分差','互补增益差'],[[s,*[a[k]-b[k] for k in ('mean','complement')]] for s,a,b in zip(SEEDS,records('Skill-S','rep'),records('SkillOpt-paper','rep'))]),'',
    '两种训练方法都能在测试时逐题三选一。SkillOpt 的三段文字各自改进；Skill-S 在训练时就考虑队友。论文式 SkillOpt 使用原生快速修改、经过验证的慢更新和跨轮次反馈。比较到 21 个位置时给它与 Skill-S 一样多的机会。三个问题、评估器、实例和模型为本次适配。','',
    '## 3．技能文字不动，曲线也会升吗？','',
    '这三条线各对应一段固定的初始 skill。agent 每次从头开始写两稿，每种问题累计最多采样 14 稿。分数是到当时为止看到的最好成绩。曲线上升说明多采样程序本身也会有收益。','',
    '![固定技能的重复采样](inner-search.png)','',
    '## 4．我们实际尝试过的修改','',
    '在种子 17 上，每个问题给两次调用，比较连续修改和两次独立写。这两种方式的初始平均分已有差别，所以同时看各自相对初始的提升。另一个改法专门改变外层提示，让模型看到难题的类型、规模、得分和以前写出的代码，并要求说明遇到两个备选动作时会怎样改变选择。','']
    trial=[]
    for s in (17,18):
        for typ in ('sequential','restart','sequential-tracefeedback'):
            path=ROOT/'skills'/f'{s}-{typ}.json'
            if path.exists():
                ds=load(path);b=[r['selection_mean'] for r in ds['history'] if r['slot']==2];trial.append([s,typ,b[0],max(b),max(b)-b[0]])
    lines +=[tab(['开发种子','改法','初始分','最好分','比初始高多少'],trial),'','程序接口的小试验也说明了挑好稿的作用。把装箱的评分条件写得更清楚后，新写的第二稿少了一批无效解。但正式流程还可以保留第一稿，所以实际入选程序的平均选择分只提高了 0.19。','',
    '[接口试验的九组结果](contract-trial/summary.md) · [实际留下的 skill 全文与训练细节](results.md) · [微软原论文](https://arxiv.org/abs/2605.23904)','']
    (ROOT/'report-zh.md').write_text('\n'.join(lines))
if __name__=='__main__':run()
