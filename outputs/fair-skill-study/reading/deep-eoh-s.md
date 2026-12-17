# 精读 EoH-S｜为什么第二条 heuristic 可以平均分更差，却更值得留下？

**先看一件事。** 假如 A 已经做好了 90 道题，第二条程序 B 也只会做这 90 道题，那么 B 的个人平均分再好，对这个 set 的帮助也可能很小。EoH-S 会逐题检查，加入 B 究竟能让哪些题改善、改善多少。Skill-S 借用了这个想法，但我们还需要验证，把程序丢掉、只留 skill 的文字，重新写代码后，这种分工还能剩多少。

原文为 Fei Liu、Yilu Liu、Qingfu Zhang、Xialiang Tong、Mingxuan Yuan 的 [EoH-S: Evolution of Heuristic Set using LLMs for Automated Heuristic Design](https://doi.org/10.1609/aaai.v40i43.41038)。[AAAI 2026，卷 40 第 43 期，37090–37098 页](https://scholars.cityu.edu.hk/en/publications/eoh-s-evolution-of-heuristic-set-using-llms-for-automated-heurist/)。[arXiv](https://arxiv.org/abs/2508.03082) 首发于 2025 年 8 月 5 日。下文页码按带附录的 [29 页 v2，2025 年 8 月 20 日版](https://arxiv.org/pdf/2508.03082v2) 计算。代码和随附数据对照[作者公开仓库，commit 7d4b1f7，2026 年 10 月 15 日](https://github.com/FeiLiu36/EoH-S/tree/7d4b1f77d1b101125cd713b1d247e3a2e46cf407)。这个版本晚于论文，无法据此断定当时实际运行的是哪一版。

## 1. 先把 CPI 算一遍

[第 2 页式 1–2](https://arxiv.org/pdf/2508.03082v2#page=2) 把一个 set 在所有题上的表现叫做 **CPI，Complementary Performance Index**。先让每条程序独立做所有题。每道题保留最小的 gap，再对这些最小值取平均，**越低越好**。gap 在这里表示比该题参考结果多花了多少成本，表中的 0.04 就是 4%。

下面是我编的计算例子，假设四张图上有三条程序，只能留两条。

| 程序或组合 | 图 1 | 图 2 | 图 3 | 图 4 | 平均 gap |
|---|---:|---:|---:|---:|---:|
| A | 2% | 2% | 2% | 18% | 6% |
| B | 2% | 3% | 3% | 17% | 6.25% |
| C | 12% | 12% | 12% | 2% | 9.5% |
| A + B，每题取较好结果 | 2% | 2% | 2% | 17% | 5.75% |
| A + C，每题取较好结果 | 2% | 2% | 2% | 2% | **2%** |

第一条留 A。接下来，B 在图 4 上只比 A 好 1 个百分点，C 能补 16 个百分点。尽管 C 单独排名最后，第二条仍会选 C。A 与 C 各自独立做题，图 4 只取 C 的结果。

**CPI 和“加入一条以后改善多少”是两个数。** 这里 A + C 的 CPI 是 2%。相对 A，整组平均改善 4 个百分点。[第 4 页式 5](https://arxiv.org/pdf/2508.03082v2#page=4) 写的 ΔCPI 是所有题改善量的**总和**，这个例子是 16 个百分点。除以 4 才等于均值改善。候选用的是同一批题，除不除以 4 都选 C。

**CPI 自身不能证明互补。** 如果 D 一条程序就在每题取得 2%，它和 A + C 的 CPI 完全相同。要回答“为什么需要 set”，还要看同样预算下，最强单条、按个人成绩选出的多条和按互补贡献选出的多条各得多少。对线上 bin packing，整条物品序列结束后才知道谁用箱最少。这里测到的是看完结果后能达到的表现，实际使用前能否选对程序是另一个问题。

## 2. 一次训练到底发生了什么？

论文分别给 TSP、CVRP、online bin packing 训练自己的 set。**一个成员是一句算法思路和一段已经写好的 Python 函数。** 以 TSP 为例，函数每一步选下一个城市。给它 128 张图，会得到 128 个 gap。保留这些逐题分数，才知道它在哪些地图上比别人强。[第 3–5 页，图 1 与实验设置](https://arxiv.org/pdf/2508.03082v2#page=3)

1. **初始化。** 给模型任务说明和函数接口，依次生成程序，建立 10 个成员的初始 set。每个新程序跑固定训练题。幸存者已有逐题成绩，下一代直接复用。可查[任务载入](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/task/optimization/tsp_construct_set/evaluation.py#L71-L85)、[评估和登记](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/eohs.py#L173-L219)。
2. **提出新成员。** CS 看两条父代在哪些题上表现差得多，要求模型参考两者写一种不同做法。LS 选一条父代，要求模型改进它。公开的 [CS、LS 提示](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/prompt.py#L35-L101) 提供思路、代码和接口，未把 128 个逐题分数直接放进 prompt。分数主要用于选父代和选下一代。可对照[附录第 13–14 页](https://arxiv.org/pdf/2508.03082v2#page=13)。
3. **从旧 10 条和新 10 条中选 10 条。** 论文把这步叫 CPM。先选平均 gap 最小的第一条。接着每次计算“把这一条加入，能在已有最好结果上再降多少”，选改善最多的，更新每题当前最好成绩，再选下一条。这个方法叫贪心选择。它没有把所有十条组合都试一遍。[第 4 页式 5](https://arxiv.org/pdf/2508.03082v2#page=4) · [代码 survival_set](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/population.py#L68-L162)
4. **达到预算停止。** 主实验用 DeepSeek-V3、LLM4AD，每个问题每次训练上限 2,000 次 heuristic 评估。这里一次指**一段新程序在一批题上评估**。TSP 的一段有效程序就会跑 128 张训练图。2,000 不是外层 2,000 代，也不等于模型请求总数。受控比较各自训练 3 次，再平均，带星号的对照直接采用其他论文已发布的单条程序。[第 5 页](https://arxiv.org/pdf/2508.03082v2#page=5) · [TSP 启动脚本](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/examples/training/tsp_set/run_eohs.py#L17-L33)

CS 用的“差异”有局限。两条程序在每题都相差 10 个百分点，绝对差之和会很大。但如果总是同一条程序赢，另一条加入 set 的实际贡献就是 0。**CS 用差异找值得尝试的方向，CPM 用真的改善决定留谁。**

## 3. 参考成绩究竟来自哪里？

先区分两个角色。**参考值**是每道题算 gap 的分母。**对照方法**是拿来比较的其他算法，如 EoH、ReEvo 或 Best Fit。Best Fit 出现在这篇论文的表 1 里，并不意味着表 1 以它为分母。

| 问题 | 论文和公开训练代码能核实的部分 | 复现时还缺什么 |
|---|---|---|
| TSP | [正文第 4 页、附录第 11 页](https://arxiv.org/pdf/2508.03082v2#page=11) 用 LKH-3 得到的路线长度作参考。[生成函数第 36–59 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/tsp/get_instance_training.py#L36-L59) 将距离放大 1,000 倍传给 elkai，设 runs=10，最后按原始距离重算路线长度。[训练评分第 112–155 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/task/optimization/tsp_construct_set/evaluation.py#L112-L155) 直接读每题已存的 baseline。 | LKH 是求参考路线的算法，不能自动当作已证明的最优值。生成函数能解释一种算法路径，但不能凭此还原所有已存数据和测试参考值。 |
| CVRP | [正文第 5 页](https://arxiv.org/pdf/2508.03082v2#page=5) 也写明 LKH。训练文件每题第五项就是 baseline。[评分第 187–204 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/task/optimization/cvrp_construct_set/evaluation.py#L187-L204) 直接拿它算 gap。 | [生成脚本第 13–44 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/cvrp/get_instance_training.py#L13-L44) 输出原始数据和送给 LKH 的输入。这里没有调用 LKH 并把结果写回第五项的完整步骤。 |
| online bin packing | [第 4–5 页](https://arxiv.org/pdf/2508.03082v2#page=4) 写的是箱数下界。[实际训练评分第 195–227 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/task/optimization/online_bin_packing_set/evaluation.py#L195-L227) 用 `int(物品总量 / 容量 + 0.5)`，即就近取整。 | 这会比常见的“总量除容量后向上取整”更宽松。仅凭训练函数不能断定所有测试表格也用了同一实现。 |

**为什么取整值得管？** 总量 1,020、每箱 100，最少也要 11 箱。若程序恰好用了 11 箱，用向上取整的 11 作参考，gap 为 0%。公开训练函数把 10.2 取成 10，算出 10%。只读核对[随附训练文件](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/examples/training/obp_set/dataset_100_2k_128_5_80_training.pkl)，128 题中 **61 题**出现两种取整相差 1 的情况。这不会改变同一题哪条程序用箱更少，但会改变该题在总 gap 里的权重。

论文按 **gap = (实际成本 − 参考成本) / 参考成本** 做最小化。三份训练 evaluator 都返回 **−gap**，所以代码选每题最大值。若从该版本的 `pop_*.json` 还原 CPI，可对每题取最高 score，再对所有题求平均并取负号。日志中某个新程序的 `Average Score` 只是它的个人成绩。[逐代存档](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/profiler.py#L51-L79) · [终端打印逻辑](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/tools/profiler/profile.py#L205-L212)

## 4. 哪些题是刻意设计的？

作者事先选了规模、分布和约束，再随机采样。[第 11–12 页的数据说明](https://arxiv.org/pdf/2508.03082v2#page=11) 给出了这些变化。这样可以让同一种规则遇到不同难点，不能预先保证哪条程序一定获胜。

| 问题 | 固定的训练题 | 合成测试题 |
|---|---|---|
| TSP | 128 张，每张 10–200 个城市。3 团或 10 团，团内标准差 0.03 或 0.07，共 4 种组合，各 32 张。中心在 0.2–0.8 范围内随机选，城市围绕中心采样。标准差小，城市挤得更紧。 | 城市改为均匀散布。正文表 2 报 50、100、200、500 四档。附录和[生成脚本](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/tsp/get_instance_testing.py#L28-L47) 另含 1,000，每档 16 张，合计 80 张。 |
| CVRP | 256 张，节点数 20–200，含仓库。位置均匀随机，车容量 10–150。作者以节点数和容量制造差异。需求分布见下段。 | 50、100、200、500 四档，每档 32 张，合计 128 张。[脚本](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/cvrp/get_instance_testing.py#L16-L34) 位置均匀，需求 1–9 均匀，容量 40–149。 |
| online bin packing | 128 条物品序列。容量 100，物品数约 200–2,000。[生成脚本](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/obp/generate_instances_weibull_training.py#L94-L110) 在 Weibull 形状 1、3、5 与尺度 5、10、20、40、80 中抽参数。 | 表 1 用 1,000、5,000、10,000 件 × 容量 200、500，每组 5 题，共 30 题。[测试脚本](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/obp/generate_instances_weibull_testing.py#L188-L245) 这部分用形状 3、尺度 45，还另外生成了正态和指数分布的题，表 1 未列。 |

**CVRP 需求分布有实质差别。** 附录写均匀需求。[训练脚本第 20–31 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/cvrp/get_instance_training.py#L20-L31) 对 1–9 分配从 5 线性降到 1 的权重，需求 1 的抽样概率是需求 9 的五倍。只读统计[训练数据](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/examples/training/cvrp_set/data_cvrp_10_150_256_withbaseline.pkl)，跳过每张图的仓库，需求 1 有 5,369 个，需求 9 有 1,098 个。按论文均匀重采样和直接用仓库文件会得到不同的训练环境。

**TSP 的 1,000 城市档有据可查。** [随附 results.xlsx](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/results/results.xlsx) 的 `TSP_CVRP_results!J13` 给出 EoH-S 约 0.12815，与 `TSP_test_all!H66:H81` 的均值一致。重画表 2 用四档，说明全部合成数据时写五档。[训练脚本末尾](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/datasets/tsp/get_instance_training.py#L98-L110) 还列了 5 团，但主程序在那里读旧文件。真正的训练入口只载入 3 团和 10 团的四个文件。

此外，[第 6 页表 3](https://arxiv.org/pdf/2508.03082v2#page=6) 单独报了公共题库的表现。[第 25–29 页表 5–10](https://arxiv.org/pdf/2508.03082v2#page=25) 列出 BPPLib 728 题、TSPLib 49 题、CVRPLib 七组共 135 题，其中 X 组只取 43 题。这些题不计入上表的合成训练题数。

## 5. 对照论文写法和当前代码

| 环节 | 论文第 3–4 页 | 公开实现 |
|---|---|---|
| CS 怎么选两条父代 | 每题 gap 的绝对差求和，选总差最大的那一对 | [population.py 第 271–338 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/population.py#L271-L338) 按总差从大到小排序，再按 1/名次随机抽。第一名机会最大，其他组合也可能被用到。10 条有效程序有 45 对，第一对被选中的概率约 23%。 |
| LS 怎么选一条父代 | 按个人平均成绩排名，靠前者更容易被抽中 | [第 222–238 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/population.py#L222-L238) 按列表现有位置加权，没有重新按个人均值排序。经过 CPM 之后，列表第二位可能就是前面例子的 C。 |
| CS 与 LS 的比例 | 各 50% 概率 | [eohs.py 第 233–263 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/eohs.py#L233-L263) 每个采样线程依次尝试 CS、LS。四个线程的返回顺序、解析失败和停止边界会影响两者实际数量。 |
| 20 选 10 | 假设产生了 10 条新候选 | [登记和去重第 189–220 行](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/population.py#L189-L220) 代码文本相同或整条成绩向量相同都判重复。进化时这些提案仍可占候选位置，选人前再过滤，有效候选可能少于 20。 |

CS 还有版本差异。[2026 年 5 月 20 日的修复](https://github.com/FeiLiu36/EoH-S/commit/164b31d1018f16461014cc10ef598f84a199115d) 纠正了抽样方向，旧版反而偏向差异小的组合。要复现时应记录使用论文的最大值规则，还是具体 commit 的概率抽样。

## 6. 论文里的哪张图才是训练曲线？

| 图 | 横轴和纵轴 | 能回答的问题 |
|---|---|---|
| [第 7 页图 2](https://arxiv.org/pdf/2508.03082v2#page=7) | 横轴是一起用几条 heuristic，对数刻度。纵轴是 CPI。EoH-S 从最后一代取，最多 10 条。其他方法从搜索历史挑个人成绩靠前的，最多 100 条。正文说明平均 3 次训练。 | 训练结束后，允许多用几条程序，成绩改善多少？它没有展示每轮训练过程。 |
| [第 15 页图 3](https://arxiv.org/pdf/2508.03082v2#page=15)、[第 16 页图 4](https://arxiv.org/pdf/2508.03082v2#page=16) | 上半部分横轴是累计评估的程序数，纵轴是 10 条程序的组合表现，越低越好。分别对应 online bin packing 和 CVRP。下半部分取早、中、晚三个时点画雷达图。 | 训练期间，当前 set 的表现怎样变化？在哪些实例上换了赢家？图注没有给独立训练间的不确定区间。 |
| [第 17 页图 5](https://arxiv.org/pdf/2508.03082v2#page=17) | EoH 和 ReEvo 在 CVRP 的训练过程。红线是个人平均表现最好的程序，蓝线是前 10 条的组合表现。 | 个人最好成绩持续改善，是否也代表前 10 条组合越来越好？图中两者可以分开变化。 |

**雷达图每根轴是一道题。** 每题只标出赢家的颜色。图 3 初期两条程序分别排第一 127 次和 1 次。最后前两条合计 79/128。图 4 末期十条分别排第一 19–33 次，分工更分散。图例没有说平分时怎样分配赢家。赢了几次也没说明赢多少，更不能直接当成删掉该成员的损失。

原文有两处易混淆。第 14 页把图 3 的题数写成 256，第 15 页图注、图例和任务设置均对应 **128**，256 属于 CVRP。图 3 最后一个快照标的是 **2,010**，正文预算写 **2,000**。当前代码在[登记新程序前记录 population](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/eohs.py#L199-L219)，[初始化后还额外执行一次 survival](https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/method/eohs/eohs.py#L317-L333)。因此复画时应直接记评估计数，不能凭代数乘 10 推断实际调用数。现有材料不足以解释这 10 次标签差异的确切原因。

### 为什么“加成员一定不会变差”不等于“训练每一代都不会变差”？

[第 2 页定理 2、3](https://arxiv.org/pdf/2508.03082v2#page=2) 的前提很重要。旧成员都保留，只多加一个，逐题取最小当然不会变差。已有成员越多，同一位新成员能再补上的部分就越少。定理 3 讨论的是**给定一批候选**，贪心选择能取得多少相对于最佳单条的组合收益。它没有给模型生成好候选需要多少次的上限。

举一个我构造的反例。两道题上，旧 set 的 A 成绩是 (0%, 10%)，B 是 (10%, 0%)，两者合起来 CPI 为 0%。新来 C 是 (4%, 4%)，D 是 (20%, 20%)。重新贪心选两条时，C 个人平均最好，会先被选。剩下无论选 A 或 B，CPI 都是 2%，反而比旧组合差。旧 set 并没有作为整体被强制保留。第 14 页所说的 2,000 次内趋稳，应当作这次实验的观察，不能推成每次都收敛的数学保证。

## 7. 结果里最值得借鉴的对照

**先看[第 7 页表 4](https://arxiv.org/pdf/2508.03082v2#page=7)。** 在 128 道 online bin packing 训练题上，完整 EoH-S 为 0.0326，去 LS 为 0.0336，去 CS 为 0.0335，改成按个人平均选人为 0.0373。这一组结果里，改变选择方式损失最大。它支持我们做“相同候选，按个人均分选三条，还是按互补贡献选三条”的对照。它没有证明所有问题都该选 10 条，也没有证明这个差距一定能迁移到 skill 文本。

**看具体列比引用最大提升更可靠。** [第 6 页表 2](https://arxiv.org/pdf/2508.03082v2#page=6) 中 TSP-500 的 EoH-S 为 0.111，次优 FunSearch Top10 为 0.157，按表内四舍五入值算，gap 相对下降约 29%。正文所说的 50%–60% 不能套到每一列。CVRP-200 一列 ReEvo Top10 为 0.173，EoH-S 为 0.180，按表格是前者较好。公开工作簿汇总页同样列出这两个值。附表 `CVRP_test_all` 的列名不完整，按生成脚本的顺序每 32 行分组也未能直接还原该汇总页。因此只能报告表中数值，无法确认背后的逐题统计过程。

## 8. 和这次 Skill-S 对齐后，哪些结论还能用？

下面按[锁定的实验方案](../neutral-study/protocol.md)、[数据与两稿评估](../fair_shared.py)、[提案](../neutral_train.py)、[训练选人](../paired_train.py) 和[最终逐题聚合](../assess.py) 核对。这一节说明方法，没有使用未公开的实验结果。

| 环节 | EoH-S | 这次结构化 Skill-S |
|---|---|---|
| 保存什么 | 同一问题的 10 条可执行程序 | 三个问题共用 3 条指导文字。每条分别指导 agent 为每个问题写程序 |
| 用什么题 | 每个问题一套训练题，直接在该套题上选择程序 | 每个问题 28 道设计题、12 道选择题。TSP 为 20/36 个城市 × 均匀/聚集，CVRP 为 16/28 个客户 × 容量 40/18，online bin packing 为 40/64 件 × Weibull 尺度 32/58。两批新测试题各 120 道，每问题 40 道 |
| 一次评估 | 运行一段程序，保留逐题向量 | 固定 skill，每个问题先写一稿，再看代码与设计题反馈写第二稿。按失败数更少、再按设计题均分更好选一稿。一个候选独立做两次这样的评估 |
| 训练预算 | 每个问题每轮实验上限 2,000 段程序 | 3 条起点 + 5 批 × 每批 3 个提案 = 18 个位置。每个位置独立评 2 次，总共 36 次。每次要给三个问题各写两稿 |
| 选 set | 合并旧 10 和新 10，逐个贪心挑 | 每题先算两次评估均值的 75% 加较差一次的 25%。组合内部逐题取最高。84 道设计题均分和 36 道选择题均分各占一半。旧三条和新三条去重后，枚举至多 20 种三条组合，取最佳 |
| 最终成绩 | 每题在已写好的程序中挑最小 gap，再平均 | 每条文字、每个问题重新独立生成 3 次。每题先算该条 skill 三次均分，再在三条 skill 间取最高，最后取各题平均。没有把 9 个结果直接挑最好 |

**本次曲线要分清两个字段。** [paired_train.py 第 52–103 行](../paired_train.py#L52-L103) 的 `merit` 是实际选 set 的目标，`selection_mean` 只看 36 道选择题，用两次生成的普通平均。枚举组合时，旧三条还能一起参选，按固定记录算出的 `merit` 很容易呈现只升不降的走势。只看选择题的均分、重写代码后的成绩都没有这种保证。画图时要标清用哪一栏，最好把独立重写的表现单列。

**我们的分数也不等于 −100 × EoH-S 的 CPI。** 本次 TSP 和 CVRP 参考程序分别选最近的未访问城市和最近可服务客户，online bin packing 用 Best Fit。可查本地项目 `src/skill_s/evaluation.py` 第 7–19、38–91 行。实际[训练计分第 178 行](../fair_shared.py#L178) 和[最终计分第 128 行](../assess.py#L128) 采用 **100 ×（参考成本 / 实际成本 − 1）**，失败记 −100，越高越好。即使用相同参考，参考 100、实际 110，EoH-S 的 gap 是 0.10，我们得 −9.09 分。逐题谁更好方向一致，平均以后数值和权重会不同。

### 对 Skill-S 最有用的下一张图

固定一次训练得到的三条文字，横轴分别用一条、两条、三条。先在选择题上确定成员顺序，再在新题上逐题算成绩。对照组让最强单条 skill 用同等生成次数反复写程序。再做一次检查，第一批生成代码里 B 赢 A 的那些题，第二批重新生成后继续由 B 赢的有多少？如果换掉代码，原来稳定补位的 skill 仍能补位，才更能说明值得保留的是这些文字。

**核对范围。** 以上数据核对仅查看公开源码、工作簿单元格和训练文件内的数组记录。使用 Python 标准库读取工作簿 XML，并用 `pickletools` 检查数据字段和数组字节，没有加载执行仓库中的序列化对象，也没有调用模型、运行 heuristic 或重新做实验。
