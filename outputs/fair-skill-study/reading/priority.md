# 先读哪些论文，准备借用哪一个想法？

如果只读三篇，建议按下面的顺序读。前两篇有正式的会议论文集，第三篇会直接影响我们怎样说创新点。

**1. 为什么保留设计方法？** [MTHS，ICML 2026 正式论文](https://proceedings.mlr.press/v306/liu26ge.html) 的 [§§2.1–2.6、图 2、§3.5](https://raw.githubusercontent.com/mlresearch/v306/main/assets/liu26ge/liu26ge.pdf#page=6) 把通用方法和具体代码分开。外层找通用方法，内层分别给 TSP、CVRP、FSSP 写程序，找出关键函数再优化。每个方法有三个任务的成绩，保留各任务强者，再按 Pareto 表现选。主表选平均最好的一条方法及其程序。另有迁移实验，换题后让模型重新写程序。这个先例意味着“两层训练”和“让模型按一段通用指导写代码”都需要引用前人。

**2. 为什么要一个 set？** [EoH-S，AAAI 2026](https://doi.org/10.1609/aaai.v40i43.41038) 的[附录图 4](https://arxiv.org/pdf/2508.03082v2#page=16) 展示同组程序里负责不同实例的成员。我们要追问，代码换掉后，这样的分工还能保留多少。另见 [LACE，Nature Machine Intelligence 2026](https://www.nature.com/articles/s42256-026-01307-8)，它把可互补的多份 heuristic 和问题接口、可用工具放进同一个框架。论文已给出很广的任务证据。我们三个问题上的研究要靠针对性对照来回答更窄的问题。

**3. 怎样排除仅仅多试了几次？** [DivSkill-SQL，2026 年 5 月预印本](https://arxiv.org/abs/2605.21792) 的[图 2 和表 2](https://arxiv.org/html/2605.21792v1) 已经把多种 skill 和重复抽样做了比较。它每道题各写 SQL，看是否有一条正确。我们的一份程序在多道题上运行，都是可行解也有路线长短之分。要查的是每条指导产生的优势有多大、能否重现，特别是在同一种题里面。这个区别决定了应报告 [ABC 与 AAA](equal-draws.md) 以及换代码后的结果。

[NeurIPS 2026 官方 Spotlight 名单](https://neurips.cc/virtual/2026/loc/sydney/events/spotlights-2026#event-151264) 列出了 SkillOpt，编号 151264。用它做 baseline 时还要核对我们实际使用的训练器和论文方法是否一致，详见[协议核查](protocol-audit.md)。

## 别人的训练曲线，能说明几轮就够吗？

| 论文和图 | 横轴在数什么 | 纵轴和能得到的启发 |
|---|---|---|
| [MTHS 图 2，ICML 2026](https://raw.githubusercontent.com/mlresearch/v306/main/assets/liu26ge/liu26ge.pdf#page=6) | 已采样的程序数 | CVRP 和 FSSP 上当前最好程序相对训练基准的差距。作者用 1,000 次程序评价的总预算，高层种群 8，低层预算 4。结构化模板在这两张图中更快找到好程序。不能推出我们的 inner loop 应改为 4。|
| [Skill-Pro 图 3，ICML 2026](https://raw.githubusercontent.com/mlresearch/v306/main/assets/mi26d/mi26d.pdf#page=8) | 训练迭代，从 0 到 200 | 平滑后的平均回报，带标准差。表 3 去掉候选验证后，任务表现从 0.606 降至 0.453。我们可检查每次接纳的改动能否在重新生成时重复，数值不能跨任务横比。|
| [Trace2Skill 图 5，EMNLP 2026 主会](https://aclanthology.org/2026.emnlp-main.758.pdf#page=8) | 已经选入的改动数 | 在 SpreadsheetBench-Vrf 上的通过率。水平线代表一次性合并所有改动的对照。水平线本身不代表训练收敛。|
| [SkillOpt 图 3，NeurIPS 2026 Spotlight](https://arxiv.org/pdf/2605.23904v2#page=12) | 训练遍数 | 展示不同数据划分上的得分。要先问训练分和测试分是否一起提高。|
| [AutoSECO 图 3 与最终重新开发](https://arxiv.org/html/2611.30139v1) | 改进 skill 的轮数 | 演化时最低 TSP gap 和重写求解器后的平均 gap 分开报告。我们也应分开画搜索期间的成绩和最终重写结果。|
| [DivSkill-SQL 图 2](https://arxiv.org/pdf/2605.21792#page=8) | 每题生成多少份 SQL | 有正确答案的题所占比例。曲线在该实验中约 8 份后变平。这里既没有迭代修改同一段代码，也没有证明 8 是 skill set 的最佳大小。|

## 下一轮最值得尝试什么？

**先看程序有没有真的变。** [初稿与修改稿的实际记录](draft-check.md) 逐题比对 28 个分数。改写了代码但全部分数不变，可能是动作相同，也可能是不同路线碰巧同分。下一步让共用 evaluator 同时记录少量决定，例如第一个改变的动作、改变当时的可见信息、是否少用一辆车。第一步只观察，不修改评分。

**再决定改哪条 skill。** [RefineEvo，ICML 2026](https://proceedings.mlr.press/v306/wu26ap.html) 根据搜索状态安排算子，并分别积累正反两种经验。可借用它判断何时换操作的想法。若两次实现对同一批题都差，CS 可以优先提出另一种选择规则。若两次实现差得很远，LS 可以先明确触发条件。对照保留现在的固定 CS、LS 次数。先用开发题确定阈值，后面换独立测试题。不要临时给落后的一侧多几次机会。

**最后查为什么要存文本。** [Trace2Skill](https://aclanthology.org/2026.emnlp-main.758/) 独立分析成功和失败的轨迹，再汇总成可复用指导。我们可以自动提炼跨问题都适用的条件，例如“先检查能否看到所有待处理对象”。对照时也让旧程序在同样预算下适配新接口。Open CVRP 已经用于画过动机图，还可作开发试验，正式迁移结论要另留没参与开发的新变体或接口。

**只留作思路的文章。** [MoH，ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/hash/c1e67cde895c3c91edb43569ad0df260-Abstract-Conference.html) 在更高层设计搜索器。[SAGE，ACL 2026 主会](https://aclanthology.org/2026.acl-long.69/) 通过强化学习让 agent 在相关任务链中积累和用好 skills。[SkillsVote，EMNLP 2026 主会](https://aclanthology.org/2026.emnlp-main.281/) 研究推荐、执行归因与更新，可留给之后的 retrieval 问题。[EMNLP 2026 Findings 的综述](https://aclanthology.org/2026.findings-emnlp.1427/) 可用来扩展检索。这几篇有正式出处，但现阶段没必要全部塞进 Introduction。

以上机制是下一轮假设。主试验不随阅读结果改变。会议录证明发表状态，具体结论仍要看任务、预算、对照和复现条件。
