# 五篇 skill 论文的训练曲线，到底在数什么？

**只有 SkillOpt 图 3 和 SkillAdam 图 4 直接展示了训练过程中分数的变化。** 前者把训练、验证、测试分开画，后者把被拒绝的修改也画出来。五篇论文都没有给出“每个 skill 让 agent 写 10 次或 20 次 heuristic 就能收敛”的依据。

先分清三种次数。**改一次 skill** 是改指导文字。**重测同一个 skill** 是文字不变，让 agent 从头再做一次同一道题。**独立训练一次** 是连 skill 的生成和修改也从头再来。下文的“未说明”表示原文没有明确报告该次数，不能填成 1。

## 图上画了什么

| 论文与位置 | 横轴与纵轴，或原文实际展示的内容 | 可以据此说什么 |
|---|---|---|
| [SkillOpt，§4.2，图 3，PDF 第 12 页](https://arxiv.org/pdf/2605.23904v2#page=12) | 横轴是第几个 epoch 结束后的检查点。SpreadsheetBench 取 1、2、4、8，SearchQA 和 LiveMath 还取 12、16。纵轴是任务得分（Hard score）。三条线分别表示训练时做题的成绩、截至当时最佳验证成绩、相应检查点的独立测试成绩。 | 可以看验证和测试的走势是否一致。验证历史最佳只会上升或持平，因为系统只接受严格改进。线变平只说明这段时间没有刷新记录。 |
| [SkillAdam，§6–6.2，图 4，PDF 第 13–14 页](https://arxiv.org/pdf/2609.08944v1#page=13) | 只画 DeepPlanning Shopping Level 1。横轴分别是尝试修改的次数、累计消耗的百万 token。纵轴是每个受评修改版本事后测得的测试准确率（%）。图中标出初始版本、接受、拒绝及慢更新。 | 测试成绩没有参与接受决定。第 8 次修改测试分高，仍被拒绝。作者明确说这张图来自一次训练，可以展示这次怎样变化，不能说明换 seed 后也一样。 |
| [WikiSkill，图 1、图 3、§5.2、附录 A.2 表 5](https://arxiv.org/pdf/2608.27454v1#page=20) | 图 1 横轴是不同执行模型，纵轴是跨 benchmark 的平均准确率。图 3 展示一次案例的修改过程。表 5 把已接受的修改按第 0–1、2–4、5–7 轮分组，统计各阶段占比。 | 例如 SealQA 的 28% 指全部已接受修改中，有 28% 发生在最后一段。它不能解释成后期准确率提高了 28%，也不能解释成后期有 28% 的候选被接受。 |
| [HDSO，§3.3、§4.1、表 1，PDF 第 5–7 页](https://arxiv.org/pdf/2606.22330v1#page=7) | 图 1、图 2 展示方法流程。表 1 报告最终 ALFWorld 成功率和每个 episode 的平均环境步数。每个 seed 评测 140 个 episode。 | 可以对照加入 skill 前后的成功率。平均步数描述 agent 做题用了多少步，无法据此判断第几轮训练趋稳。 |
| [EvoSkill，§3.3–3.4，表 2、图 3，PDF 第 6–7 页](https://arxiv.org/pdf/2603.02766v2#page=7) | OfficeQA 图 3 横轴是答案允许的相对误差，从 10% 到 0% 逐步变严。纵轴是准确率（%）。不同曲线代表不同训练数据比例、合并后的技能库及基线。 | 0% 容差下合并技能库为 68.1%，最好的单次结果为 65.8%。可以讨论合并经验，但横轴与训练轮次无关，合并技能库也不同于每道题试完所有 skill 再挑最高分。 |

## 每次更新和每次重跑分别做了什么

| 方法、作者与版本 | 优化对象及每轮工作 | 同一道题的重复数和完整训练次数 |
|---|---|---|
| [SkillOpt，Yifan Yang 等，2026，arXiv 2605.23904v2，§3.2–3.6、§4、附录 C.1 算法 1](https://arxiv.org/pdf/2605.23904v2#page=22) | 修改一份 skill。默认训练 4 个 epoch，每步通常收集 40 道训练题的执行记录，分成每批 8 条做分析。从第 2 个 epoch 开始，慢更新通常抽 20 道题比较前后版本。各 benchmark 有调整。 | 算法对新文本调用一次验证流程，相同文本可复用分数。流程内部每题独立重做几次、图 3 独立训练几次均未说明。数据划分用的 seed 42 不能回答这两个问题。 |
| [SkillAdam，Gaoyuan Li 等，2026，arXiv 2609.08944v1，§4.1–4.2、§5.3、§5.7、§6.1](https://arxiv.org/pdf/2609.08944v1#page=9) | 修改一份 skill，保留优化记忆，根据近期效果波动调整修改量。一次 iteration 是一次小批次修改尝试。在同一批题上比较旧版和候选版。 | §5.3 明确说每道测试题评一次。训练时同题同版本独立重做数未另报。图 4 是一次完整运行。§5.7 的 3 次是评审模型给文字质量打分，不能算作 3 次训练。 |
| [WikiSkill，Liyan Tang 等，2026，arXiv 2608.27454v1，§3.2.4、§4.2、附录 A.1、C、D.2](https://arxiv.org/pdf/2608.27454v1#page=19) | 维护 skill 库和持续积累的 wiki。按附录 D.2 的计数方式，每轮跑一遍训练集，最多抽 8 条记录供整理，再新增或修改一个 skill。整库验证成绩严格提高才保留修改，wiki 始终保留。验证满分可提前结束。 | 算法 1 每轮每道验证题写出一条轨迹，未额外报告对同一候选反复执行后取平均。每种方法完整独立训练 3 次，平均最终测试成绩。附录的 1,000 次是对已有测试结果重新抽样。 |
| [HDSO，Fangxin Shang、Yehui Yang，2026，arXiv 2606.22330v1，式 3、算法 2、§4.1](https://arxiv.org/pdf/2606.22330v1#page=6) | 训练过程共 3 个大轮次。每次提案最多 8 个假设。对同一题分别用现有库、加入候选后的库执行。三阶段依次用 4+2、8+4、32+12 道题，前者为希望改善的题，后者检查有没有拖累其他题。 | 式 3 每题每种条件各写出一条轨迹，额外重复未说明。主结果默认平均 3 个 seed。三个筛选阶段、三个训练轮次、三个 seed 各有不同含义。 |
| [EvoSkill，Salaheddin Alzubi 等，COLM 2026，arXiv 2603.02766v2，§2.2、§3.1、§6、附录 B 算法 1](https://arxiv.org/pdf/2603.02766v2#page=10) | 维护多个候选 agent 配置。每轮根据失败记录新增或修改 skill 文件，在验证集评估候选，最后返回最好的配置。最多 20 轮，连续 5 轮没有提升就停。 | 每个候选提交一次验证流程，内部逐题重复数未说明。§6 明确说大部分实验只跑一次，表 3 的系统提示词和 skill 对照跑了 3 次，报告均值和标准差。 |

## 对 Skill-S 画图的建议

1. **外层看 skill set 怎么变。** 横轴用累计使用的 skill 评估机会。在 neutral-study 的 Skill-S 设定下，3 个初始 skill 各评 2 次，第一个完整 set 出现在 6。此后每批 3 个候选各评 2 次，依次画 12、18、24、30、36。纵轴分别画当轮保留 set 的选择分和历次最高选择分。注明是否用了波动惩罚，把 6 个 seed 的原始走势也保留下来。
2. **内层看程序怎么变。** 固定同一个 skill，横轴才用第几版 heuristic。纵轴画每版在同一批题上的分数。在这组实验中每次只有两版，只能比较第一版和第二版，无法判断第 10 或第 20 版会怎样。
3. **最终测试单独报告。** 在训练结束后用固定 set 重新生成代码，再比较平均分和问题内互补收益。只测过最终版本时，不补画中间版本的测试线。若最后几轮没有进步，可以写“在本次预算内，最后几轮没有观察到明显提升”。


## 论文题名与作者记录

- Yifan Yang 等（2026）。[SkillOpt: Executive Strategy for Self-Evolving Agent Skills](https://arxiv.org/abs/2605.23904v2)。
- Gaoyuan Li 等（2026）。[SkillAdam: Stable and Efficient Skill Evolution for Agents](https://arxiv.org/abs/2609.08944v1)。
- Liyan Tang 等（2026）。[WikiSkill: Compiling Agent Experience into Persistent Knowledge for Skill Evolution](https://arxiv.org/abs/2608.27454v1)。
- Fangxin Shang、Yehui Yang（2026）。[Hypothesis-Driven Skill Optimization for LLM Agents](https://arxiv.org/abs/2606.22330v1)。
- Salaheddin Alzubi 等（COLM 2026）。[EvoSkill: Automated Skill Discovery for Multi-Agent Systems](https://arxiv.org/abs/2603.02766v2)。这里的 v2 指同一篇论文的第二稿。另一篇 [EvoSkill v2](https://arxiv.org/abs/2610.25931) 未纳入本表。
