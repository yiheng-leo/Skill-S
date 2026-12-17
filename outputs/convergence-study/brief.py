"""Add plain-language key findings and the independently scored follow-up."""
from readout import ROOT,SEEDS,load,st
from summarize import tab
def run():
    p=ROOT/'report-zh.md'; s=p.read_text()
    prefix="""**一句话结果**：三次 Skill-S 训练都出现了上升、随后趋平的曲线。把训练时留下的程序直接用于新题，Skill-S 平均 5.28 分，论文式 SkillOpt 为 5.38 分。只留下文字、重新写三次程序再比较，Skill-S 得 −1.39，SkillOpt 得 2.53。三条 Skill-S 确实比单用它自己最好的一条多得了 3.68 分，但组合的绝对成绩还有差距。

**最值得记住的例子**：在一张 20 城市的新地图上，整体较弱的 S21 三次都比队友 S03 走得短；换一张图，S03 又更好。这里能清楚看到谁帮了谁。[两张真实地图和路线长度](test-example.md)

"""
    s=s.replace('## 我们到底训练了什么？',prefix+'## 我们到底训练了什么？',1)
    r=load(ROOT/'rerank/scores.json')
    rows=[]
    for m,data in r.items():
        for g,name in [('original','原来选定的三条'),('shortlist-original','从六条中按原分数重选'),('shortlist-calibrated','每条独立写两次后重选')]:
            ds=[vals[g] for vals in data.values()]
            rows.append([m,name,st.mean(a['mean'] for a in ds),st.mean(a['complement'] for a in ds)])
    extra=['','## 8．发现成绩不稳定以后，我们又做了什么？','',
    '在主实验中，一份好程序有时会让它对应的文字看起来特别好。为检验这一点，我们给双方同样的第二次选择机会。在原来的候选里先找六条不同文字，然后让每条文字独立产生两份程序，用两次的平均成绩重选三条。另设一个便宜的对照：保留这六条，但只按原来的分数重选。','',
    '这项试验是在看到主实验后设计的，所以重新生成了另外 72 道题，并在打开它们之前锁定所有组合。每条 skill 在新题上用两份独立于这次选拔的程序评估，先求两份程序的逐题平均，再在三条中挑最好。部分程序直接复用以前生成的代码，所有新地图都首次评分。主表使用三份程序，这张表用两份，所以只在同一张表内比较。','',
    tab(['方法','选三条的办法','新题平均分','互补增益'],rows),'',
    '所有对比都只在这三类问题、这些实例生成规则和一个模型上验证过。三个训练种子共用同一组测试题。','']
    p.write_text(s+'\n'.join(extra))
if __name__=='__main__':run()
