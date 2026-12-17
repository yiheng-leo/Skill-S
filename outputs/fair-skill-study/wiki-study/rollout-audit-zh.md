# Skill-S 找到过哪些有效的路线设计思路？

原版 Skill-S 在 seed 102 找到过一个值得重试的办法。**先分别假设下一站选 A、B、C，再把每条路往后试走，最后只执行总路程最短的方案的第一步。** 这里的“一步”指访问一个客户。整个试走过程都在一份 Python heuristic 里完成，不增加 LLM 调用次数。

## 在同一批训练地图上，往后看几步有帮助？

我手写了一个小实验，固定“后面总去最近的可行客户”，只改变每个候选方案试走的客户数，包含第一站。TSP 每次选下一站都比较。CVRP 只在车从仓库出发且至少有三个客户可选时比较，途中按最近可行距离走。模拟中如果装载量不够就回仓补货。每段路只计一次，完成配送才加最后一次回仓。

| 平均分，越高越好 | 1 站 | 2 站 | 5 站 | 11 站 | 走到结束 |
|---|---:|---:|---:|---:|---:|
| TSP，28 张地图 | 0.00 | −9.82 | −5.90 | +0.75 | +9.23 |
| CVRP，28 张地图 | 0.00 | −0.69 | +5.82 | +14.29 | +16.31 |

以 2 站为对照，走到结束在 TSP 上 26 胜、1 平、1 负，CVRP 上 27 胜、1 平。只看两站可能选了一开始很近、最后却要绕远的路。分数是每张地图的 `100 × (参考距离 / 实际距离 − 1)` 再取平均，0 分表示和参考算法持平。

## 这个想法从哪里来？

之前两批原版 Skill-S 的 6 个 seeds（101–103、201–203）共评估了 182 个新的 CS/LS 候选，排除了初始 skills。每个问题每个候选有两版代码。以下按代码语法分组，保留两版，避免只看好成绩。原始均分保留失败时的 −100 分，有效均分只统计 28 张地图都成功的版本。

| 代码里能观察到的写法 | TSP 有效 / 全部 | 原始 / 有效均分 | CVRP 有效 / 全部 | 原始 / 有效均分 |
|---|---:|---:|---:|---:|
| 循环中移除元素 | 18 / 19 | −2.03 / +3.41 | 16 / 18 | −9.22 / +2.13 |
| 无上述标记，读取两个客户间的距离 | 250 / 261 | −13.09 / −9.38 | 188 / 205 | −12.25 / −4.32 |
| 其余可解析代码 | 77 / 83 | −12.42 / −5.60 | 134 / 141 | −21.44 / −17.34 |
| 语法错误 | 0 / 1 | −100 / — | 0 / 0 | — |

逐张地图重算了两个问题里得分最高的版本，和已保存的 56 个分数全部吻合。

- **TSP，s35 第一版，+10.66**。试走到结束，第一段路算了两次。第二版加了一个永远不会满足的条件，结果退回到最近邻，分数为 0。可见即使代码里写了模拟，实际运行时也可能根本没用上。
- **CVRP，s24 第一版，+13.88**。在仓库比较第一站及其后最多十站，途中允许回仓。原代码只在模拟提前截断时额外计回仓路程，和上表的统一规则略有不同。

循环标记只表示在 `while` 或 `for … in range` 内出现 `remove/pop`。距离标记只检查 `distances[a][b]` 的两个变量名不同且都不叫 `current/depot`。它们无法证明实际试走了多少步。所有有效循环标记都来自 seed 102，两版代码也不独立，无法据此判断其他 seeds 能否稳定复现。

## 下一轮可试的一条 skill

> For each feasible first move, copy the visible state. If all remaining work is visible, simulate a greedy completion, accounting for resource resets and final costs exactly once. Choose the least costly completion and execute only its first move. Recompute at the next decision. If the feasible list hides unfinished work, use the cheapest feasible move until a reset reveals it. For an unknown arrival stream, use the tightest feasible existing fit without guessing future arrivals. Break ties by index.

这是手写的待测 skill，bin packing 的规则也有待验证。完整模拟更费 CPU。下一轮应固定运行时间上限、LLM 预算和初始 set，在新数据上检查 agent 是否能反复写出能运行的模拟代码，以及它能否补上其他 skills 的弱点。这次只用了 design 训练地图，不能据此判断是否胜过 SkillOpt。

在本机运行 `python3 -B rollout_audit.py` 可从原始记录复查统计和手写实验。脚本只解析模型生成的源代码，重算时使用独立手写规则。
