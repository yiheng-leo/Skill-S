# Skill-S 相关的九篇算法设计论文

截至 2026 年 12 月 13 日，能从公开来源确认正式发表的有 **EoH-S、LACE 和 ReEvo**。另六篇按 arXiv 预印本引用，暂未核实正式接收或刊发记录。日期取 arXiv 首次提交日，期刊和会议另列正式年份。下列数字都来自各自论文，题目、预算和指标不同，不能与 Skill-S 的得分直接排名。

## 与核心主张最接近，建议必引

| 论文与出处 | 和我们最相关的证据 |
|---|---|
| Fei Liu 等，[EoH-S: Evolution of Heuristic Set using LLMs for Automated Heuristic Design](https://doi.org/10.1609/aaai.v40i43.41038)。[AAAI 2026，40(43)，37090–37098](https://scholars.cityu.edu.hk/en/publications/eoh-s-evolution-of-heuristic-set-using-llms-for-automated-heurist/)。[预印本 2025-08-05](https://arxiv.org/abs/2508.03082)。 | [式 2、图 2、附录](https://arxiv.org/html/2508.03082v2) 已按每题最好的 heuristic 算 CPI，使用 CS、LS，并将 10 条互补程序与按个人成绩挑出的前 10 条比较。TSP、CVRP、在线 bin packing 分别用 128、256、128 道训练题，各自设计程序 set。 |
| Zirui Zhu 等，[AutoSECO: Automated Skill Evolution for Cross-Problem Combinatorial Optimization with General-Purpose LLM Agents](https://arxiv.org/abs/2611.30139)。预印本 2026-11-23。 | [表 IV](https://arxiv.org/html/2611.30139v1) 在 TSP 上训练一条 skill，冻结后在 4 个问题上测试，每个条件、每个问题都从头开发 3 次 solver。TSP 平均 gap 为 0.52%，SkillOpt 为 0.98%。其中的 3D bin packing 和我们的在线一维任务有区别。**重新生成三次已有先例。** |
| Junhao Qiu 等，[AlgoEvo: Self-Evolving Agentic Search for Automated Algorithm Discovery](https://arxiv.org/abs/2609.15820)。预印本 2026-09-14。 | [第一版附录 F.1 表 10](https://arxiv.org/html/2609.15820v1) 和[第二版 §4.4](https://arxiv.org/html/2609.15820v2) 已把 6 种算法设计方法分别提炼为 skill，交同一 agent 使用。第二版表 4 的 CVRP → CVRP-DR 实验中，冷启动成本 10.314，加经验后 9.816。这个实验回答的是经验迁移。 |
| Huatian Gong 等，[Large language models discover complementary heuristics for combinatorial optimization](https://www.nature.com/articles/s42256-026-01307-8)。[Nature Machine Intelligence 8，1569–1580](https://doi.org/10.1038/s42256-026-01307-8)，2026-10-01。 | LACE 是方法名。作者在时间限制下选互补的专用 heuristic，在 36 个 CO-Bench 问题上报告平均 0.945，最强既有 LLM 对照 0.870。引用正式题名，[同名方法的 Zenodo 项目](https://doi.org/10.5281/zenodo.21886438) 是配套资料。 |
| Oguzhan Gungordu 等，[EPOCH: Coverage-Aware Evolution with Experiential Preference Optimization for LLM-based Automated Heuristic Design](https://arxiv.org/abs/2610.17379)。预印本 2026-10-12，原稿注明在审。 | [表 1、附录 B](https://arxiv.org/html/2610.17379v1) 用逐题覆盖来选择父代和分配搜索机会，也训练生成模型。Llama-3.1-8B 在 TSP-50 上，Top-1、Top-3、Top-10 的 gap 分别为 9.61%、7.62%、5.73%。后两者在每题选成本最低的程序。 |
| Qinglong Hu 等，[Beyond Average Performance: Dynamic Instance Clustering and Specialized Algorithm Design in LLM-Assisted Evolutionary Search](https://arxiv.org/abs/2608.03129)。预印本 2026-08-04。 | [DyCA 表 1](https://arxiv.org/html/2608.03129v1) 按算法在各实例上的表现动态分组。4 项任务中，作者报告相对 InstSpecHH 和 EoH-S，成绩最差的 10% 实例上平均改善 15.2%。**尾部表现**回答困难题做得怎样，**互补性**还要看是哪条 skill 帮了哪些题。 |

## 根据论文侧重点补引

| 论文与出处 | 适合放在哪里 |
|---|---|
| Shaofeng Zhang 等，[Evolving Parallel Algorithm Portfolios via Potential-Aware Instance Generation with LLMs](https://arxiv.org/abs/2608.06808)。预印本 2026-08-07。 | 若讨论如何构造训练题，应引 [PIAC §V](https://arxiv.org/html/2608.06808v1)。它让算法和实例一起进化。在 6 种分布的贪心构造实验中，TSP 平均 gap 从 EoH-S 的 14.83% 降到 11.90%，相对下降 19.76%。 |
| Xinyuan Song、Zekun Cai、Liang Zhao，[AlgoSkill: Learning to Design Algorithms by Scheduling Human-Like Skills](https://arxiv.org/abs/2606.29999)。预印本 2026-06-29，作者注明在审。 | 若讨论 skill 的定义或如何调用，应引[图 3、表 1](https://arxiv.org/html/2606.29999v1)。它在一次算法设计中调度不同步骤，如抽象、检查约束和证明。表 1 覆盖 275 道编程题，只展示有提升的模型。请与 Qiu 等的 AlgoEvo 分列。 |
| Haoran Ye 等，[ReEvo: Large Language Models as Hyper-Heuristics with Reflective Evolution](https://proceedings.neurips.cc/paper_files/paper/2024/hash/4ced59d480e07d290b6f29fc8798f195-Abstract.html)。[NeurIPS 2024 主会，卷 37](https://doi.org/10.52202/079017-1381)。[预印本 2024-02-02](https://arxiv.org/abs/2402.01145)。 | 若介绍用语言反馈改写 heuristic，可引这篇。覆盖 5 类算法、6 个组合优化问题。若比较 ReEvo Top10，另引使用该设置的 EoH-S。 |

## 对 Skill-S 写作的建议

可以把问题收在一句话里。**把一组 skills 的文字固定下来，让 agent 重新写代码后，原来由 B 补上 A 弱点的那些题，B 还能反复补上吗？** 先与同预算下重复使用一条强 skill 比，再换一批新代码复核分工。已有论文分别研究过程序互补、单条 skill 迁移、重复开发 solver 和逐题取优，单独任何一项都不足以作为首创主张。
