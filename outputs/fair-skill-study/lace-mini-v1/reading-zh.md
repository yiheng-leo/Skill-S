# LACE 里哪些做法适合 Skill-S

论文题为 [Large language models discover complementary heuristics for combinatorial optimization](https://www.nature.com/articles/s42256-026-01307-8)，发表在 Nature Machine Intelligence。LLM-driven Algorithm Construction via Complementary Evolution 是框架名。阅读时对照了[作者代码的固定版本](https://github.com/PJ-NTU/LACE/tree/d772b74690075f641be8077e69748ec482e9febf)与[期刊补充材料，第 24–27 页](https://media.springernature.com/full/springer-static/esm/art%3A10.1038%2Fs42256-026-01307-8/MediaObjects/42256_2026_1307_MOESM1_ESM.pdf#page=24)。

## 从一个例子理解 CC

两条 skill 可能分别建议先去最近的客户、先解决位置偏远的客户。CC 可以让 agent 写出一个新规则，用当前输入能看见的信息，决定什么时候走近的，什么时候优先处理远的。这里举的是说明用的例子。正式实验里所有规则都是模型生成的。

这和 Skill-S 的互补发生在不同地方。CC 在一条 skill 内部作选择。Skill-S 还会在多条 skills 中保留彼此能补足的成员。如果 CC 把两条规则的优点都写进一条，单条 skill 可能更强，整组相比单条的额外收益可能反而变小。需要同时看绝对分数和互补收益。

## 论文怎么做

LACE 为每个问题搜索一组能直接运行的程序。在一轮中，从五个生成算子中随机抽取，出错时调用两个修复算子。把现有程序和新候选放在一起，逐题排名，挑出一组使每题组内最佳名次的平均值尽量小。测试时再按实际目标值给整组评分。见 [主流程](https://github.com/PJ-NTU/LACE/blob/d772b74690075f641be8077e69748ec482e9febf/lace/evolution/evolve.py#L455-L528) 和 [排名选择](https://github.com/PJ-NTU/LACE/blob/d772b74690075f641be8077e69748ec482e9febf/lace/evolution/milp_selection.py#L43-L68)。

论文默认评估 40 个问题，每个问题 10 条程序，128 个开发实例，6 轮搜索。补充材料图 5 每种配置跑一次。下面数字是论文的 Avg Score，和我们相对参考程序的分数没有直接换算关系。

| 删除的算子 | 算子做什么 | 论文删除后 | 比完整版本少 |
|---|---|---:|---:|
| 无 | 完整 LACE | 0.950 | — |
| LR | 更可能挑强者，局部改一条决定 | 0.928 | 0.022 |
| RR | 更可能挑弱者，诊断后重写核心做法 | 0.920 | 0.030 |
| CC | 挑逐题名次差大的两条，依据可见特征切换策略 | 0.904 | 0.046 |
| CS | 对比相对强、弱的两条，再设计新做法 | 0.927 | 0.023 |
| DI | 找全组共同假设，尝试不同思路 | 0.934 | 0.016 |
| ER | 运行出错时修程序 | 0.850 | 0.100 |
| EI | 超出时间限制时降低计算量 | 0.878 | 0.072 |

来源为[补充材料 5.2 和图 5](https://media.springernature.com/full/springer-static/esm/art%3A10.1038%2Fs42256-026-01307-8/MediaObjects/42256_2026_1307_MOESM1_ESM.pdf#page=25)和[七个算子的实现](https://github.com/PJ-NTU/LACE/tree/d772b74690075f641be8077e69748ec482e9febf/lace/evolution/operators)。下文用 SYN 指 LACE 的 CS，避免与 Skill-S 的 complementary search 混淆。LACE 原文的选择消融中，优化名次比简单按平均名次拿前 10 条的平均分高 0.149。两者在难题上差异更大，详见补充材料图 4。

## 我们保留和改变的部分

- I-O-T-H 定义输入、输出、工具和初始 heuristic。我们现在只需要固定的任务接口、合法性检查、计分和共同的初始 skills。自动生成这些内容会连题目和起点一起变。加入缺少接口的新问题时，再考虑单独验证自动生成流程。
- 第 1–5 个算子改写一条通用的 skill 文本。agent 为三个问题分别把这条 skill 写成程序。保留 Skill-S 同一个编辑格式和 270 词的替换上限。对 RR 和 DI 这可能更难。原 CS 能看见部分低分题，LACE 的提示按各自设计使用父代文字、排名或胜负数。因此比较的是整套提案方式。
- 抽父代用 84 道设计题，先平均同一条 skill 的两次实现。选 set 用 84 道设计题及 36 道选择题，保留有效性约束。主实验用原 Skill-S 选法。LACE 风格的排名对照用全部 120 题逐题求最佳名次，小规模枚举三元组即可。另做 2×2 检查，保持两部分题各占一半，再分别改变计分尺度和跨实现检查。
- [原版的排序代码](https://github.com/PJ-NTU/LACE/blob/d772b74690075f641be8077e69748ec482e9febf/lace/evolution/rank_matrix.py#L15-L40)在同分时给排在前面的程序更好的名次。我们 6 次训练进入末轮的父代中，bin packing 有 63/168 次三条 skill 的两次程序全部同分。将每次原末轮候选池按所有顺序重排，保持分数和最终破同分规则不变，仅让同分题按位置排先后，6 个池分别选出 13、4、10、8、9、10 种不同 set。这个检查用我们的数据，不代表论文中的问题也有同样现象。试验中让同分者共享平均名次。见 [核查脚本](tie_audit.py)。
- 真正互补还需要双向检查。A 每次都第一而 B 每次都第三，它们的名次差也很大，却看不到 B 有什么独到优势。所以我们记录每对父代各自赢多少题、打平多少题，以及换一个程序实现后能不能继续赢。
- 这次固定在最后一轮，目的是控制之前积累的经验完全相同。对 5 种生成方法做等次数单独替换、固定 3 个提案的 10 种组合、一次去掉一个以及用原 CS 补回预算。ER 与 EI 另取原来全部 648 个内层搜索中首次有错误的 20 个，只换第二轮的提示，保留原模型、代码、错误、随机参数和预算。原仓库允许多轮修复，触发条件也有不同。本实验不能作为原版 LACE 的复现成绩。
