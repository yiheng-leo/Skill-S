# 从审稿人的角度看，Skill-S 还要证明什么？

**最值得检验的是，换一批新生成的 heuristic，同一组 skills 还能不能补上彼此做差的题。** 如果 A 和 B 各写一次程序，取两者较好的结果，分数上升可能只是多试了一次。审稿人会问，把两次机会都给 A，结果会怎样？

## 哪些部分已有先例？

| 已有工作和原文位置 | 已经做过什么 | Skill-S 还可以追问什么 |
|---|---|---|
| [AutoSECO，Zirui Zhu 等，III-C、IV-A4、表 IV](https://arxiv.org/html/2611.30139v1) | 每次候选 skill 让新 agent 从头开发一次 solver。最终每个条件、每个问题独立开发三次，考察单条 skill 在多个问题上的迁移。 | 冻结一整个 set 后，成员各自擅长的实例能否重复出现？ |
| [MOSCOPT，Zhenyu Zhang、Jiudong Yang，图 1、表 3、§5.3](https://arxiv.org/html/2609.14399v1) | 联合优化 skill 池与选择器，在执行前或执行途中挑出多条放入同一上下文，还分析了共同激活。 | 每条 skill 分开生成一个程序，能否测出独立、可重复的贡献？ |
| [EvoSkill-S1，Yujun Wang 等，§§4.4–4.5、图 5](https://arxiv.org/html/2611.22610v1) | 在固定容量下，综合问题覆盖、可靠性和多样性，合并多个互补 skill 库，再检索给解题 agent。包含代码题。 | 用每个实例上实测的改善来选 set，重新生成后改善会剩多少？ |
| [CPPO，Yilong Li、Suman Banerjee、Tong Che，图 1、表 1](https://arxiv.org/html/2605.27000v1) | 针对一道代码题，联合提出四种思路，每种写一个解，同等尝试次数下比较至少一个通过的概率。 | 固定可复用文本，同一份 heuristic 跑一批实例，比较各实例解的质量。 |
| [AlgoEvo，Junhao Qiu 等，§§3.2–3.3、表 4](https://arxiv.org/html/2609.15820v1) | 按设计范式激活 skill，把多个任务支持的经验写回。另有跨任务经验转移实验。 | 同一设计范式内保留多条 skill，相比只用一条反复生成，哪些题会做得更好？ |
| [AlgoSkill，Xinyuan Song、Zekun Cai、Liang Zhao，图 3、§§3–4](https://arxiv.org/html/2606.29999v1) | 调度抽象、约束分析、状态设计等步骤，通过树搜索和验证逐步完成一个算法。 | 多条完整的设计指导独立使用时，能否稳定产生互补结果？ |
| [EoH-S，Fei Liu 等，Complementary Population Management、表 4](https://arxiv.org/html/2508.03082v1) 和 [LACE，Huatian Gong 等，摘要](https://www.nature.com/articles/s42256-026-01307-8) | 已经研究了互补的可执行 heuristic 组合。EoH-S 也已有 CS、LS 和按每题增益贪心选成员的办法。 | 保存的是指导文本。换掉所有旧代码后，训练时观察到的互补性还能否保留？ |

还要留意 [SEPO，Daiwei Chen 等，§4.2](https://arxiv.org/html/2611.34760v1)，它已根据生成行为的差异选择 prompt 组合，用于创意生成。文字写得不同、输出风格不同、在不同实例上反复获胜，这三件事要分开衡量。

## 最有判别力的三个检查

1. **换 skills 比多抽几次有用吗？** 先在验证集选定最强单条 skill。假设 set 有三条，比较 A、B、C 各写一次和最强单条独立写三次。两边都可以每题取最好，模型、修改次数、执行时间上限相同。另加从相同候选中按个人均分选前三的对照，分开判断文本质量和互补选择的作用。[Gomes 与 Selman，§4](https://www.cs.cornell.edu/gomes/pdf/2001_gomes_ai_portfolios.pdf) 已讨论不同算法和同一算法多次独立运行的区别。
2. **究竟是不是同一条 skill 在补同一批题？** 冻结所有文本，在同一批未参与训练的实例上独立重写多轮。第一轮记下每题的赢家，第二轮只看这条 skill 新写的程序还能赢多少，换轮次交叉检查。另与验证集提前选好的每个问题一条专用 skill 比。每次从头生成，不能继承上一轮代码。这个检查只用于事后分析，不能作为上线前就能选对 skill 的证据。
3. **把程序生成的随机性算进去。** 一份程序跑了几十张地图，独立生成次数仍然只有一次。按训练 seed 和独立重写轮次报告差值、胜负和波动。每轮先算 set 成绩，再跨轮取平均。把所有轮的程序放在一起取最好，会偷偷增加选择机会。在线 bin packing 尤其要说明，等整条序列结束再选最省箱的程序只能说明潜力。

## 引言怎么写

可写成 *We study whether a fixed set of algorithm-design skills retains complementary strengths across instances when an agent regenerates the heuristics from scratch under a matched generation budget.*

避免声称首次训练互补 skills、首次让 agent 从头写 solver，或首次用多种策略生成代码。若只有每轮取最好后均分提高，可以写“多次生成下的组合收益”。要写“同样的分工稳定复现”，还需要第二项检查。若对照采用 [SkillOpt，Yifan Yang 等，图 2](https://arxiv.org/html/2605.23904v1)，应说明原方法优化单份文档，重复运行、统一的 heuristic evaluator 和每题挑最好属于本研究的比较设置。
