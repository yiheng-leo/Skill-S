# Skill-S 的训练曲线该怎么画？

**先画当前保留的 3 条 skill 在固定的 36 道 selection 题上的成绩。** 另加一条线，在同一个 set 里挑一条平均表现最好的 skill，让它单独做完全部题。两条线的距离，能直接回答这一组比固定用一条多得多少分。

假设同一轮只有两道题。A 得 9、3 分，B 得 4、8 分。固定用 A 或 B，平均都是 6 分。每道题看完成绩再选，平均是 (9 + 8) / 2 = 8.5 分。多出来的 2.5 分是理想选择下的潜在收益。实际能不能提前选对，要另外测。

## 最值得看哪几张图

下表的页码按链接中的 PDF 计。训练曲线、最终测试成绩和分组稳定性回答不同问题。

| 原文 | 横轴和纵轴 | 每一步保留什么，测试时用什么 |
|---|---|---|
| [EoH-S，附录图 3–5，页 15–17](https://arxiv.org/pdf/2508.03082v2#page=15) | 横轴是累计采样的 heuristic 数，纵轴是整组的互补表现 CPI，越低越好。图 3 为 online bin packing，图 4 为 CVRP。图 5 对照 EoH 和 ReEvo，红线看单条最优，蓝线看前 10 条逐题取优。 | 旧 10 条和新 10 条合并，先留平均最好的一条，再逐次加入能让整组 CPI 改善最多的一条，直到 10 条。最终用选出的 heuristic 代码逐题求解。见[式 2 和式 5](https://arxiv.org/pdf/2508.03082v2#page=4)。 |
| [EPOCH，附录 E.3，页 17](https://arxiv.org/pdf/2610.17379v1#page=17) 与 [图 4，页 20](https://arxiv.org/pdf/2610.17379v1#page=20) | 横轴是训练集上累计评估的 heuristic 数，最多 1,000。纵轴是截至当前的最低训练成本。TSP 同时画 1、3、10 条，至少 5 次运行取平均，阴影表示标准差。 | 每道训练题的最佳代码进入长期档案。即使停滞后重组当前种群，档案仍保留。最终始终包括训练均分最好者，其他成员按各自在多少题上最优排序。测试逐题取这些代码的最低成本。见 [§3.5](https://arxiv.org/pdf/2610.17379v1#page=4) 和[附录 B](https://arxiv.org/pdf/2610.17379v1#page=13)。 |
| [PIAC，§V.D，正文图 4，页 11](https://arxiv.org/pdf/2608.06808v1#page=11) | 横轴为算法评估次数，最多 400。纵轴为组合在指定**测试分布**上的目标值，越低越好。分开画 TSP 和 CVRP 各两种分布。 | [式 10–11](https://arxiv.org/pdf/2608.06808v1#page=6) 先贪心组队，再尝试用新算法替换一名旧成员，整组有正收益才换。每 100 次算法评估还会扩充训练题。适合参考它的分图方式。若根据过程曲线调整参数，我们应留一个独立验证集来画，最终测试题最后才用。 |

**读 EoH-S 有两个容易混的地方。** [图 2](https://arxiv.org/pdf/2508.03082v2#page=7) 改变的是拿几条 heuristic 来用。图 4 则一直用 10 条，比较搜到第 30、600 和 2,000 个样本时由谁赢哪些题。图 3 前一页文字把 bin packing 写成 256 题，但图注、图例计数和表 1 都支持 128。CVRP 图 4 是 256 题。论文没有在图 3–5 明说每个点是否都取过历史最优，不能凭线条平滑就作此假设。

## 另四篇适合作什么对照

| 原文 | 能读出的信息 |
|---|---|
| [EoH，§3.2、§4.2，图 3，页 8](https://arxiv.org/pdf/2401.02051v3#page=8) | 横轴为代数，图中共 20 代。纵轴为 TSP 平均差距百分比或 FSSP 平均完工时间，越小越好。蓝点是生成的 heuristic，红线是当代最优，橙线是当代成员均值。父代和可执行的新代码按个人成绩留前 10，测试选出的代码。橙线没有逐题挑人。 |
| [ReEvo，§6.3，图 4b，页 9](https://papers.neurips.cc/paper_files/paper/2024/file/4ced59d480e07d290b6f29fc8798f195-Paper-Conference.pdf#page=9) | 横轴为 heuristic 评估次数，最多 100。纵轴是单条最佳目标值，方向随问题而变。每种设置跑 3 次。[原作者代码](https://github.com/ai4co/reevo/blob/main/reevo.py#L433-L458) 用交叉生成的候选更新当前种群，再加入变异候选，另存历史最佳代码并返回。这里没有原生的前 10 条组合曲线，EoH-S 图 5 是后者的对照实验。 |
| [QDEvo，§2.3、§3，表 1–2](https://arxiv.org/pdf/2607.11916v1#page=3) | 图 1 是流程图。所核版本没有随预算变化的训练曲线。按代码相似度分组，组内同时比较解的质量和运行时间，保留没有被其他候选全面超过的代码。报告 HV 越高越好、IGD 越低越好。它没有验证一条文本 skill 重新生成代码后能否保持优势。 |
| [DyCA，§4.1–4.2，图 3，页 8](https://arxiv.org/pdf/2608.03129v1#page=8) 与 [图 6，页 21](https://arxiv.org/pdf/2608.03129v1#page=21) | 图 3 横轴为按分布排好的 240 道 bin packing 训练题，纵轴为 4 个专家组，颜色表示排名。图 6 随重新分组的轮次追踪分组相似度 ARI 和 NMI。它衡量的是分组是否稳定。DyCA 共享候选代码，按加权互补收益维护组合，正式对照测试用最终互补组。 |

## 对我们这轮实验的具体建议

1. **横轴标成累计评估机会。** 按[这轮协议](../neutral-study/protocol.md)，Skill-S 从 3 条初始 skill 开始，每条从头评价两次，所以第一个完整 set 在 6。每轮再提 3 条，各评价两次，接下来是 12、18、24、30、36。一次评价包含 TSP、CVRP、bin packing 各两稿代码。SkillOpt 的 3 条独立训练链各有 12 次机会，有些会跳过。横轴对齐只代表机会相同，实际模型调用和 token 另列。
2. **纵轴用当前保留的 set。** 先对同一 skill 同一道题的重复分数取平均，再逐题取 3 条中的最高分，最后平均 36 题。分数越高越好。若还要展示截至当前的最佳成绩，单独标明。历史最好成绩按定义不会下降。当前 set 的 selection 均分允许回落，因为[实际留人规则](../paired_train.py)还考虑 design 题和两次实现中较差的表现。
3. **测试时单独检验能不能重现。** 上述算法论文评估已找到的代码或算法组。Skill-S 多一层，最后留下的是文字。锁定文字后，让 agent 重新从头写 3 次代码，再按相同顺序算测试分数。中间轮次没有重写记录时，只画训练或 selection 曲线，最终重写结果独立报告。单凭曲线平台不能证明文字已经学会稳定分工。

## 书目信息

- Fei Liu 等，[EoH-S](https://doi.org/10.1609/aaai.v40i43.41038)，AAAI 2026，40(43)，37090–37098。附录图号取 arXiv:2508.03082v2。
- Oguzhan Gungordu 等，[EPOCH](https://arxiv.org/abs/2610.17379)，2026，arXiv:2610.17379v1。
- Shaofeng Zhang 等，[Evolving Parallel Algorithm Portfolios via Potential-Aware Instance Generation with LLMs](https://arxiv.org/abs/2608.06808)，2026，arXiv:2608.06808v1。
- Fei Liu 等，[Evolution of Heuristics](https://proceedings.mlr.press/v235/liu24bs.html)，ICML 2024，PMLR 235，32201–32223。图号取 arXiv:2401.02051v3。
- Haoran Ye 等，[ReEvo](https://proceedings.neurips.cc/paper_files/paper/2024/hash/4ced59d480e07d290b6f29fc8798f195-Abstract.html)，NeurIPS 2024，卷 37。
- Nam Do Khanh 等，[QDEvo](https://arxiv.org/abs/2607.11916)，GECCO 2026 海报，arXiv:2607.11916v1。
- Qinglong Hu 等，[Beyond Average Performance](https://arxiv.org/abs/2608.03129)，2026，arXiv:2608.03129v1。
