# SkillOpt 精读 · 为什么改了 skill，分数却一直不动？

**先看我们自己的例子。** 在第一组训练的 seed 301，SkillOpt 第 1 条训练链（chain-0）真的改了文字，agent 也真的写出了不同的 TSP、CVRP 和 bin packing 程序。但第 1 次修改前后，36 道验证题的成绩逐题相同。照论文的规则，平手就退回旧版。这条链后来又试了 10 次，最终仍然导出初始 skill。第 1 次修改记录 (local archive) · 整条链 (local archive)

这件事要拆开看。**文字改了，程序可能只改了写法。程序行为改了，分数可能没变。分数变了，也可能只在这次写出的程序上有效。** 我们之前看的一条历史最好曲线，把这些情况都藏起来了。下面先讲原论文，最后回到这 36 道题。

- **论文**取 Yifan Yang 等人的 [SkillOpt v2，2026-05-25](https://arxiv.org/abs/2605.23904v2)，页码按 [27 页 PDF](https://arxiv.org/pdf/2605.23904v2) 标注。会议状态可核对 [NeurIPS 2026 Spotlight 名单](https://neurips.cc/virtual/2026/loc/sydney/events/spotlights-2026#event-151264)。
- **官方实现**锁定本机检出的 [Microsoft/SkillOpt，1729976](https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60)，提交时间 2026-12-02。它晚于论文 v2。下文的代码链接都指向这次提交，不能据此推断作者 5 月跑每张表时开了哪些命令行选项。
- **我们的实验**只读核对 [neutral 方案](../neutral-study/protocol.md) 及 seed 301、302、303 已完成的训练记录。本文没有使用这批实验的最终测试成绩。

## 1 · 微软的 agent 到底学了什么？

一次训练开始时，给 agent 一份文字说明 S₀。做题的模型叫 **target**，看做题过程、改这份说明的模型叫 **optimizer**。两个角色可以由同一个型号的模型担任。模型权重都固定。一次训练最后留下 **一份** `best_skill.md`，以后做题只把它交给 target。部署时无需再叫 optimizer，但仍需读取这份文字并完成任务。[§3.1–3.2，页 4–5](https://arxiv.org/pdf/2605.23904v2#page=4) · [§3.7，页 6](https://arxiv.org/pdf/2605.23904v2#page=6)

看作者公开的 SpreadsheetBench 实物最直观。[原版第 13–16 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/envs/spreadsheetbench/skills/initial.md#L13-L16) 已经教 agent 查看表格、写 Python、运行并确认写入成功。[训练后的第 37–48、105–108 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/ckpt/spreadsheetbench/gpt5.5_skill.md#L37-L108) 多了一条具体经验。某些库能把公式写进工作簿，却不会替你计算结果。如果评分程序直接读取单元格里的值，agent 就要先算出结果、写到指定范围，再重新打开检查。这里学到的是**在什么条件下，原本看似正确的操作会失败，下一次该怎么做**。这条建议依赖这套评分方式，不宜推广到所有 Excel 任务。[图 4、§4.5，页 15–16](https://arxiv.org/pdf/2605.23904v2#page=15)

对我们来说，skill 可以写“模拟结束前，先检查 agent 是否看得到全部剩余候选”。这句话可以指导 agent 写不同的 Python 函数。真正决定下一座城市或当前物品放哪个 bin 的，是生成的函数。这个额外的“文字 → 程序”环节来自我们的任务设计。

## 2 · 用 80 道 SpreadsheetBench 训练题，走完一次训练

以下题量取自[官方公开划分，第 27–38 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/data/README.md#L27-L38)。以下正确题数仅为教学举例。三个分区在开始前就分开。

| 这一批题 | 有多少 | 实际拿来做什么 |
|---|---:|---|
| train | 80 | 看 agent 怎样做题、哪里出错，据此提出修改。 |
| selection，也叫 validation | 40 | 用同一批题比较修改前后，决定哪版能留下。它反复参与训练决策。 |
| test | 280 | 主实验选定文字后才用，用于报告对没参与选拔的题的表现。 |

**第 0 步。** 先拿 S₀ 做 40 道 selection 题。假设对了 24 道，当前分和历史最高分都是 60%。即使训练中从未成功改进，初始版本也是一个合法的最终结果。[算法 1，第 1–3 行，页 22](https://arxiv.org/pdf/2605.23904v2#page=22) · [初始化代码](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1160-L1185)

**第 1 个 epoch，第 1 次普通修改。** 一个 epoch 指按本轮安排走一遍训练题。这里每批 40 道，所以每个 epoch 有两次普通修改机会。每次按如下顺序进行。

1. S₀ 先指导 target 做第一批 40 道 train 题。保留输入、行动、工具反馈、最终结果等，合在一起叫一次做题记录（trajectory）。
2. 假设 23 道做对、17 道做错。两组分开，每小组最多 8 道。成功组分成 8、8、7，失败组分成 8、8、1。于是 optimizer 要分析 **6 组**。它既找反复出现的错误，也找应当保留的好做法。[§3.3，页 5](https://arxiv.org/pdf/2605.23904v2#page=5) · [分组代码](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/gradient/reflect.py#L588-L605)
3. 先各自合并成功和失败建议，再消除两边的重复和矛盾，优先修复反复出现的错误。每次可以在末尾新增、在指定位置插入、替换或删除内容。若当步预算是 4，即使有 9 条修改建议，也最多挑 4 条合进 **同一份候选 S₁**。它只参加一次验证。这里的 4 指改动条数上限。若建议没超过上限，代码直接全部保留，省去一次排序调用。[附录 C.2.1–C.2.6，页 21–25](https://arxiv.org/pdf/2605.23904v2#page=21) · [排序代码](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/optimizer/clip.py#L49-L99)
4. 在那 40 道 selection 题上测 S₁。如果对了 25 道，62.5% 大于 60%，就换成 S₁。如果仍对 24 道，即使补回了旧版做错的 3 道、同时弄错了别的 3 道，也会拒绝。**这种平手对单条 skill 没有平均收益，却可能对一个 set 有价值。** 还需检验那 3 道能否稳定改善，以及队友能否覆盖损失。
5. 第 2 批 40 道 train 题用刚留下来的版本。optimizer 会看到本轮已观察到的错误模式，以及哪些修改被拒绝、分数怎样变化。这个记录在下一个 epoch 重新开始。[§3.5，页 6](https://arxiv.org/pdf/2605.23904v2#page=6) · [每轮重置](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1216-L1223) · [写入反馈](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1714-L1744)

**第 2 个 epoch 起，轮末另做两件事。** 从 train 抽同样的 20 道题，让上轮末和本轮末的两个版本分别做这些题。区分以前错现在对、以前对现在错、两次都错、两次都对。20 是不同训练题的数量。每轮可重新抽题，配对发生在同一轮的两份 skill 之间。[§3.6，页 6](https://arxiv.org/pdf/2605.23904v2#page=6) · [配对采样](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1868-L1914)

| 名称 | 写给谁看 | 什么时候生效 |
|---|---|---|
| slow update（跨轮总结） | 做题的 target | 更新 skill 里一块保护区，普通修改不能碰。论文要求新版通过 selection 后才换上。 |
| meta skill（给修改者的经验） | 以后改文字的 optimizer | 指导它下次怎样分析、合并和选择建议。不会作为另一份 skill 与 target 一起部署。 |

第 1 轮末只放空的保护区。第 2 轮末首次写 meta，最早在第 3 轮影响普通修改。第 4 轮结束时新写的 meta 已没有后续轮次可影响。两种总结通常共用同批比较记录。[附录 C.2.7–C.4，页 26–27](https://arxiv.org/pdf/2605.23904v2#page=26) · [空保护区](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1853-L1867) · [meta 实现](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L2180-L2292)

**算清一次训练的预算。** 按论文 4 个 epoch、每批 40、每批改一次、每次都成功产生新候选来算，最多是初始 1 份 + 普通修改 8 次 + 跨轮修改 3 次，共 **12 个验证机会，最后只交 1 份 skill**。如果每题只记一次完整执行，不复用缓存，普通训练有 320 条做题记录，跨轮比较有 3 × 20 × 2 = 120 条，验证最多 12 × 40 = 480 条。按论文算法 1 再给最终 skill 做 280 道 test 题。一次完整执行可能有多次模型调用，另有 optimizer 的调用，所以这些数字不能当 API 请求数。官方程序还可额外测初始和最后版本，详见下文。

## 3 · 哪些超参数有依据，哪些还不确定？

### 论文默认值与官方实现

论文[第 8 页默认设置](https://arxiv.org/pdf/2605.23904v2#page=8)、[附录 C，页 20–22](https://arxiv.org/pdf/2605.23904v2#page=20)与[官方基础配置第 80–120 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/_base_/default.yaml#L80-L120)可交叉核对。下表按公开划分和本机 YAML 计算，普通修改步数为 `向上取整(train 题数 ÷ (batch_size × accumulation))`。默认每批 40，accumulation 为 1，即一批提出一个候选。小批次最后剩多少用多少。若设为 2，则先收集两批做题与分析记录，再合成一次修改。[计算步数](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L945-L975) · [打乱、取批和验证采样](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/datasets/base.py#L435-L516)

| 问题及官方配置 | train / selection / test | 每轮普通修改次数 | 4 轮普通修改次数 | 一道题内部怎样做 |
|---|---:|---:|---:|---|
| [SearchQA](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/searchqa/default.yaml#L6-L32) | 400 / 200 / 1400 | 10 | 40 | 默认单轮问答 |
| [SpreadsheetBench](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/spreadsheetbench/default.yaml#L6-L34) | 80 / 40 / 280 | 2 | 8 | 默认 multi，最多 30 轮 |
| [OfficeQA](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/officeqa/default.yaml#L6-L34) | 50 / 24 / 172 | 2 | 8 | 最多 24 轮工具交互 |
| [DocVQA](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/docvqa/default.yaml#L6-L28) | 107 / 53 / 374 | 3 | 12 | 默认单轮 |
| [LiveMath](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/livemathematicianbench/default.yaml#L3-L22) | 35 / 17 / 125 | 1 | 4 | 默认单轮，选项顺序可打乱 |
| [ALFWorld](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/alfworld/default.yaml#L3-L29) | 39 / 18 / 134 | 1 | 4 | 一个 episode 最多 50 步 |

六行题量逐项核对了[公开数据清单](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/data/README.md#L27-L53)和各目录的 train、val、test 的 `items.json` 数量。多数清单只给 ID。表中是可推算的日程，不等于作者每次真实执行的日志。训练数据相同的情况下，各 epoch 可重新打乱顺序。选择集和测试集大小配置为 0 时，通常使用相应分区全部数据。代码里的 `valid_seen` 对应 selection，`valid_unseen` 对应 test。[数据分区映射](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/datasets/base.py#L153-L161)

另有四个容易混淆的数量。

- **16 个 analyst workers** 是并行上限，机器较慢可以调小。**8** 可以分别指每组分析的题数和一次合并的输入数量，两者在配置中分开。
- **4 → 2** 是普通修改最终保留条数的上限，默认用余弦曲线逐步减小，整数取整。若 8 步都进入排序，依次为 4、4、3、3、3、2、2、2。[计算公式](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/optimizer/scheduler.py#L80-L94) · [最终筛选](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1445-L1459)
- **最多 3 次反思** 出现在论文第 8 页。官方[更新记录第 141–145 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/CHANGELOG.md#L141-L145)明确说旧的 `max_analyst_rounds` 参数只被解析和记录，没有传给反思过程。本次代码每组发起一次分析请求，`retries=3` 是请求重试设置。这里没有三次成功回答取均分的依据。[失败组](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/gradient/reflect.py#L385-L397) · [成功组](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/gradient/reflect.py#L482-L493)
- **4 个 epoch** 是默认给的训练长度。官方[训练说明第 38–39 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/docs/guide/dl-analogy.md#L38-L39)明确写了没有“连续几次修改被拒就停”的规则。[无有效建议时](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1369-L1391)会记为跳过，继续执行后面的预算。

### 同一条 skill 到底测几次？

[算法 1 第 14–19 行](https://arxiv.org/pdf/2605.23904v2#page=22)和[验证实现](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1591-L1614)对一个新文本调用一次整批 selection 评估，按文本指纹缓存。再次遇到相同文本时可直接复用。[计分函数](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/utils/scoring.py#L26-L43)对返回结果求平均。[SearchQA](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/envs/searchqa/rollout.py#L439-L456)默认每个待处理题目启动一次完整任务。其他问题可能在同一次任务中改代码、用工具或连续决策。**原版没有一个通用的“每条 skill 先独立写 3 个程序再平均”步骤。**

论文 v2 没有明确列出主表每个条件从头独立训练多少次、每项重复结果的标准差、图 3 的独立运行数或 bootstrap 区间。只能填“未报告”。`split_seed=42` 固定的是数据划分。仓库中另有 [SkillOpt-Sleep 的评估工具](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt_sleep/evalkit.py#L1-L13)，[默认先按题平均多个 seed 的结果](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt_sleep/evalkit.py#L456-L480)，再[配对抽样 10,000 次计算区间](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt_sleep/evalkit.py#L254-L307)。这是对现有成绩重新抽样，既不调用模型，也不能作为论文主实验做过这些统计的证据。

### 论文与代码不完全一致的地方

| 需要核对的事 | 一手材料 | 我们采用的解释 |
|---|---|---|
| slow update 要不要先通过验证 | [§3.6](https://arxiv.org/pdf/2605.23904v2#page=6)、[算法 1 第 31 行](https://arxiv.org/pdf/2605.23904v2#page=22)和 [C.3](https://arxiv.org/pdf/2605.23904v2#page=27) 都要求通过。官方 [YAML 第 101 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/_base_/default.yaml#L99-L105) 默认关闭这项额外要求。 | 我们明确设为 true，和论文一致。官方也在[更新记录](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/CHANGELOG.md#L157-L161)中区分了论文设置。 |
| ALFWorld 的 selection 大小 | [论文第 8 页](https://arxiv.org/pdf/2605.23904v2#page=8)写 140。官方[公开清单](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/data/README.md#L36-L38)和本机文件均为 18。 | 两个数字保留来源，无法由现有材料判断表 1 各次实际用了哪一份。 |
| LiveMath 的 batch | [论文第 8 页](https://arxiv.org/pdf/2605.23904v2#page=8)写 35 道训练题，rollout batch 200。当前 YAML 指定 40。 | 当前[加载器](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/envs/livemathematicianbench/dataloader.py#L233-L276)会截到已有的 35 道。不能据此推断作者把每题做了约 6 遍。 |
| 训练量消融的数据比例 | [表 2(a) 说明](https://arxiv.org/pdf/2605.23904v2#page=8)写 4∶1∶5。[附录 C](https://arxiv.org/pdf/2605.23904v2#page=21)写 2∶1∶7。 | 无法从 v2 唯一恢复这个消融。主实验默认比例另见[页 20](https://arxiv.org/pdf/2605.23904v2#page=20)，不要由此改动我们的划分。 |

### 当前版本和最终导出版本为何有时不同？

[官方判断逻辑](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/evaluation/gate.py#L194-L230)先比较候选和当前版本。严格提高才接受，超过历史最好才同时更新导出版本。若从初始版起所有修改都严格验证，这两份通常一致。官方还有[默认的慢更新路径](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L2083-L2147)，它可以直接把新指导写进当前版，再测分或读取缓存，保留之前的历史最好版本。

举例，历史最好 80 分，直接写入后当前版变 75 分。下一次普通修改到 78 分可以替换当前版，导出仍保留 80 分。若启用 [`eval_test`](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L2312-L2378)，最后文本与历史最好不同时，程序再用 selection 检查最后文本，有严格提高才提升为最佳。然后用 test 测[初始版、最佳版和末版](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L2380-L2492)，末版和最佳相同时复用结果。这个额外验证只处理末版，不能据此断言历史上每个直接写入的中间版本都竞争过导出资格。

复画曲线也要留意。原生 [summary 的每轮末分数](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L2541-L2554)取自该轮最后一个普通步骤。若轮末的 slow update 成功，要额外合并 `slow_result.json`。我们的[适配器第 216–229 行](../native_baseline.py#L216-L229)按实际顺序补入了这三次机会，并读取原生导出的 `best_skill.md`。

## 4 · 图 3 真的展示了收敛吗？

打开[第 12 页图 3](https://arxiv.org/pdf/2605.23904v2#page=12)。横轴是训练到第几个 **epoch**，图上相邻两点的间距相同，但从第 2 轮到第 4 轮实际增加两轮，从第 4 轮到第 8 轮增加四轮。三个面板纵轴范围也不同，不能直接比较斜率。纵轴是 hard score，下面把原图的 0 到 1 换算成百分数。数字按 PDF 线条坐标和刻度估读到约 0.1 个百分点，非作者发布的原始日志。

| 问题和线条 | 第 1 轮 | 第 2 轮 | 第 4 轮 | 第 8 轮 | 第 12 轮 | 第 16 轮 |
|---|---:|---:|---:|---:|---:|---:|
| SpreadsheetBench · 蓝，训练做题 | 87.5 | 88.7 | 87.5 | 92.5 | — | — |
| 橙，验证历史最好 | 37.5 | 80.0 | 80.0 | 80.0 | — | — |
| 绿，测试 | 50.4 | 71.1 | 73.2 | 74.6 | — | — |
| SearchQA · 蓝，训练做题 | 82.8 | 84.8 | 86.5 | 85.3 | 84.3 | 86.5 |
| 橙，验证历史最好 | 84.5 | 86.5 | 86.5 | 86.5 | 86.5 | 86.5 |
| 绿，测试 | 85.0 | 85.6 | 86.3 | 86.0 | 85.9 | 85.9 |
| LiveMath · 蓝，训练做题 | 51.4 | 62.9 | 57.1 | 57.1 | 62.9 | 65.7 |
| 橙，验证历史最好 | 76.5 | 76.5 | 76.5 | 76.5 | 76.5 | 82.4 |
| 绿，测试 | 56.8 | 60.8 | 62.4 | 60.8 | 56.8 | 56.8 |

**关键是看 LiveMath。** 第 12 到 16 轮，橙线涨了约 5.9 个百分点，绿线仍约 56.8%，低于第 4 轮的 62.4%。若验证集用公开的 17 道题，5.9 个百分点恰好约等于多答对 1 道题。图中只能看到两个成绩怎样变化，没法确定哪一道题改变了。

橙线记录历史最好值，天然只能持平或上升。蓝线是训练时实际做题的成绩，一轮内可能先后使用不同版本。绿线是各检查点对应的未见题成绩。论文用这张图观察验证和测试是否同向。它没有逐点给出文档指纹、是否重新做测试、是否从同一条长训练截取各点等细节。因而不能由橙线持平、绿线变化就断定是同一份 skill 反复测量产生了波动。默认 4 轮与这张延长到 8、16 轮的分析也要分开。

**对我们的意义。** 即使验证曲线很平，也只能说“这段预算内，已有规则没有挑出更高分的版本”。要判断 skill 本身稳定变好，需要冻结文字，交给 agent 从头写新程序，在没用于改文字或挑版本的题上再测。图 3 没有比较每个 skill 写 2、10、20 次程序的效果。

## 5 · 哪些实验证据最值得带回 Skill-S？

### 实际分数和对照

在[表 1，页 7](https://arxiv.org/pdf/2605.23904v2#page=7)中，同一模型、执行方式和 benchmark 算一个条件。7 个模型 × 6 个 direct chat 问题，加 GPT-5.5 的两种工具环境各 5 个问题，共 52 个条件。作者报告 SkillOpt 在已测方法中每格最高或并列最高。各格比较对象不同，EvoSkill 出现在工具环境中。作者的 [§4.1，页 10–11](https://arxiv.org/pdf/2605.23904v2#page=10)把 GPT-5.5 的 6 个 direct chat 成绩等权平均，无 skill 约 58.8，SkillOpt 约 82.3，每个问题挑表现最好的对照方法再平均约 76.9。这里每个问题只取一个对照方法。我们的 set 在同一问题内部，每道题还可能选不同成员，两种平均不能混用。

[表 2 和表 3，页 8](https://arxiv.org/pdf/2605.23904v2#page=8)更能帮助我们判断哪些做法值得试。下表按表格直接读数，单位为百分数。三列都用 GPT-5.5 同时承担做题和编辑两种角色。

| 条件 | SearchQA | SpreadsheetBench | LiveMath |
|---|---:|---:|---:|
| 表 3 默认设置 | 87.1 | 77.5 | 61.3 |
| 删除被拒绝修改的记录 | 85.5 | 72.9 | 58.9 |
| 仅去掉 meta，保留 slow | 85.1 | 75.7 | 58.1 |
| meta 和 slow 一起去掉 | 86.3 | 55.0 | 59.7 |
| 取消编辑数量限制 | 84.6 | 75.7 | 57.3 |
| 表 2(e) 固定编辑预算 | 87.3 | 80.7 | 62.1 |
| 表 2(f) slow 抽 10 题 | 86.4 | 74.3 | 65.3 |
| 表 2(f) slow 抽 40 题 | 86.9 | 75.4 | 54.8 |

1. **先记住哪些改法已经失败过。** 去掉被拒记录，三列分别少了 1.6、4.6、2.4 个百分点。对 Skill-S 的 LS，可以尝试只给上一条被拒修改和它造成的具体后果，成本比堆进完整历史低。是否有效仍需独立比较。
2. **跨轮总结值得有条件地试。** 同时去掉 slow 和 meta，SpreadsheetBench 少了 22.5 个百分点。表中没有单独“去掉 slow、保留 meta”的对照，所以不能把这 22.5 点全归给其中一项。也看不到单独关闭验证 gate 的成对数字。
3. **默认设置不等于每个问题的最好设置。** 表 2(e) 固定预算在这三列都高于余弦设置。LiveMath 抽 40 题一行比默认抽 20 题低 6.5 点，和[正文第 11 页](https://arxiv.org/pdf/2605.23904v2#page=11)概括的偏差范围不符。公开 LiveMath 训练划分只有 35 题，当前代码对单次抽样做切片，不能把 40 解读成一定用了 40 道不同题。表 1 主结果、表 2 不同设置、表 3 默认值和图 3 也不能当作同一条训练记录拼接。
4. **换模型只说明特定条件下能迁移。** [表 4，页 9](https://arxiv.org/pdf/2605.23904v2#page=9)中，把 GPT-5.4 的 SpreadsheetBench skill 给 mini 用，分数从无 skill 的 36.1 提高到 45.5，在 mini 上直接训练得 47.5。[表 5，页 14](https://arxiv.org/pdf/2605.23904v2#page=14)同一问题上，mini 自己改文字得 43.2，由 GPT-5.5 改得 47.5。换编辑者会影响结果，不能拿这两个数字推断我们换模型一定会涨多少。

### 作者真正花了多少预算？

[表 6，页 14](https://arxiv.org/pdf/2605.23904v2#page=14)报告 GPT-5.5 训练 GPT-5.5 的**训练 token**和被接受的修改次数。下面 M 表示百万。接受一次可能同时改了多处。它与尝试次数、生成多少个程序、独立训练次数是四种量。

| 问题 | 初始 → 导出 token | 接受的修改次数 | 训练 token |
|---|---:|---:|---:|
| SearchQA | 16 → 857 | 4 | 213.8 M |
| SpreadsheetBench | 224 → 1,995 | 4 | 21.4 M |
| OfficeQA | 145 → 883 | 1 | 20.8 M |
| DocVQA | 81 → 959 | 3 | 188.2 M |
| LiveMath | 154 → 379 | 1 | 23.2 M |
| ALFWorld | 516 → 1,321 | 2 | 59.3 M |

“只接受了一次修改”仍可能花几千万 token。另一个核对点是表 6 给 OfficeQA 的每提升 1 点成本为 1.1 M，而[第 15 页](https://arxiv.org/pdf/2605.23904v2#page=15)同时给出 20.8 M 和相对无 skill 提高 39.0 点。直接相除约 0.53 M。基于现有信息无法确认作者采用的分母。我们只采用可直接核实的总量，自己的实验另报输入、输出、调用次数，以及对照起点。

作者在[附录 B，页 20](https://arxiv.org/pdf/2605.23904v2#page=20)主动指出四个限制。需要可靠的自动评分和独立验证数据，训练成本需要多次复用才能摊薄，一个文档可能难以容纳差异很大的流程，换任务或分布仍需重新验证。[第 17 页展望](https://arxiv.org/pdf/2605.23904v2#page=17)把跨领域技能库列作未来方向。这给了 Skill-S 一个研究问题，能否训练出多个互补的设计方法，还需要用我们的结果回答。

## 6 · 我们究竟用了多少原版 SkillOpt？

**用了官方训练器，换了任务、执行器和计分方式。** 我们的 [native_baseline.py 第 13–20、181–200 行](../native_baseline.py#L181-L200)直接调用官方 `ReflACTTrainer`。普通修改、分组分析、合并、排序、被拒记录、slow 和 meta 都走官方流程。我们打开了论文要求的[慢更新验证分支](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/engine/trainer.py#L1994-L2060)。以下是需要单独写进实验设置的差异。

| 项目 | 我们具体怎样做 |
|---|---|
| 训练目标 | 一条链同时面对 TSP、CVRP、online bin packing，最终只导出一份 skill。每个 seed 从三份共同起点各跑一条链，取三个导出文档组成 set。论文主表按 benchmark 训练和评估单份文档。 |
| 改文字与写代码 | 都用 DeepSeek-V4-Flash，编辑模型温度 0.3、单次输出上限 8,000，写程序默认温度 0.7、上限 2,200。分析并发设为 1。[模型适配](../native_baseline.py#L168-L200) · [写程序参数](../fair_shared.py#L84-L88) |
| 训练题 | 每个问题 28 道 design，共 84 道。每个新 skill 的程序都在本问题全部 28 道上评。给 optimizer 提建议时，每轮另从这 84 道里用 80 道，分两批各 40，未使用的 4 道轮换。跨轮比较另从 84 道取 20 道。[采样实现](../native_baseline.py#L38-L69) |
| 生成 heuristic | 先写第一版 Python。第二次把同一份 skill、第一版代码及 28 个 design 分数交给 agent 再改一次。优先留下无效题更少的版本，再比 28 题平均分，平手留第一版。一份新 skill 对应 3 个问题 × 2 稿，共 6 次写代码。**同一问题的各道题共用程序。** [两稿流程](../fair_shared.py#L182-L217) |
| 验证 | 每个问题留下一段程序，跑该问题 12 道 selection 题，共 36 道。以 `100 × (参考成本 / 实际成本 − 1)` 计分，无效记 −100。平手为 0，越高越好。普通训练的成功标签为严格高于 0。验证使用 `soft = (分数 + 100) / 10000` 的均分，保持原始均分的排序，浮点舍入除外。[计分](../fair_shared.py#L170-L180) · [转换及反馈](../native_baseline.py#L141-L165) |
| 复用 | 相同文本在一条链内可直接读旧结果。做普通反思和跨轮比较时也从已保存的程序及成绩取对应的题。不会因为选中 40 道反思题，就另写 40 份程序。[查找及复用](../native_baseline.py#L110-L141) |
| 最终测试 | 关闭原生 `eval_test`，读出每条链真正的 `best_skill.md`。冻结文档后，每个问题从头独立生成三次，每次仍做两稿。每道题先对同一 skill 的三次成绩取平均，再从三份 skill 的均分中选最高，最后对题目求平均。每组测试 120 题，每类 40。这个数衡量事后选得最好的潜力。要事先决定使用哪一份，还需另测选择策略。[方案第 7–12 行](../neutral-study/protocol.md#L7-L12) · [文档核验](../neutral_compare.py#L81-L94) |

**预算匹配到哪一层？** 每个 seed 给 SkillOpt 3 条链 × 12 次机会。Skill-S 则给 3 个起点加 5 轮 × 3 个候选，每个文本从头评两次，同为 36 次机会。SkillOpt 可以试更多文本，Skill-S 给每个文本更多次独立实现。两边试过的不同文本数、实际 token 和运行时间都可能不同。

核对 usage 记录 (local archive)中 301–303 三个 seed 的训练调用，按调用路径去重，把共同的 54 次写代码分别计入每种方法独立运行需要的预算，不含测试。原生适配器[返回的 token 占位值为 0](../native_baseline.py#L168-L178)，实际消耗以公共网关记录为准。

| 三个 seed 合计 | 写程序调用 | 改 skill 相关调用 | 输入 token | 输出 token | 合计 token |
|---|---:|---:|---:|---:|---:|
| SkillOpt 适配版 | 636 | 680 | 3,552,994 | 424,760 | 3,977,754 |
| Skill-S 结构化版 | 648 | 45 | 637,743 | 135,313 | 773,056 |

SkillOpt 的 680 次包括分析 428、合并 184、排序 14、slow 27 和 meta 27。总计 108 个候选机会，落地 106 份评估记录，每份写程序 6 次。两种方法合并计算实际用量时，需扣除重复归属的共同起点 48,392 token。此处只说明预算结构，不能用更少的 token 推断质量更好。

## 7 · 从我们自己的 9 条训练链，查到两个具体问题

### 一次被接受的修改，到底帮到了谁？

看 seed 301 的 chain-1 (local archive)。下表从候选文档及逐题分数 (local archive)还原，两个 bin packing 案例按 36 道验证题从 1 开始编号。

| 训练过程 | 第 9 题 | 第 24 题 | 36 题平均分 | 结果 |
|---|---:|---:|---:|---|
| 初始 skill | −5.000 | 0.000 | 7.3911 | 起点 |
| 第 2 次普通修改 | 0.000 | −2.857 | 7.4507 | 接受 |
| 第 3 个 epoch 的 slow update | 0.000 | 0.000 | 7.5300 | 接受，最终导出 |

第 1 次修改没过。第 2 次新增一条建议 (local archive)，大意是碰到与参考方法打平时，要真的试一种不同的做法。其他 34 道成绩不变，第 9 题多得 5 分，第 24 题少得约 2.857 分，所以均分仅提高约 `(5 − 2.857) ÷ 36 = 0.0595`。后来跨轮修改 (local archive)补回第 24 题，其余 35 道不变。程序是重新生成的，这段过程说明当时为什么接受，不能证明那句话一定造成了改善。

在这三组 seed 共 9 条链，72 次普通修改接受 10 次，27 次跨轮修改接受 2 次。99 次尝试里有 32 次，候选文档和至少一份程序源码都变了，36 题分数却逐项完全相同。分数相同仍可能走过不同路线。仅凭分数不能证明模型忽视了 skill。

### 跨轮总结时，模型能看到多少真实差异？

这是本次核对发现的一个**公平性风险**。可从 9 条链的训练目录 (local archive)复核，每条查看 `native/slow_update/epoch_02` 到 `epoch_04` 下的 `comparison_pairs.json`，并对照各链 `history.json`。27 次比较 × 20 道题，得到 540 行配对记录，同一道题可以重复出现。

- 20 次比较的前后版本引用同一条已经评过的记录。对应 400 行，前后执行记录也完全相同。它们仍能提示哪些题持续做差，但没有展示新旧程序的差异。
- 其余 7 次共 140 行，连续分数有 21 行上升、13 行下降。按“是否严格超过参考”的标签看，只有 **1 行**从失败变成功。另外 33 行前后都超过参考，统一标记为稳定成功。
- 官方[生成跨轮提示的第 360–398 行](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/optimizer/slow_update.py#L360-L398)对稳定成功的案例省略两段轨迹，只把 soft 分显示到小数点后两位。我们的 34 行变化全部在显示时消失，只有跨越 0 的那行仍可从成功标签和轨迹看出变化。[meta 也沿用同一段格式化逻辑](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/optimizer/meta_skill.py#L45-L61)。

举例，如果原始分数从 +5 升到 +12，换算后是 0.0105 和 0.0112。文字提示里都显示 0.01，且都标为成功。优化模型看不出这一题改善了 7 分。**验证时实际比较的均分仍使用完整数值。** 普通修改也能看到带原始分数的反馈。因此问题集中在给 slow 和 meta 的这段跨轮反馈，不能据此断言整个训练器失效或它导致了哪一方落后。

## 8 · 下一次研究，建议先回答这三个问题

以下是给 Skill-S 的建议，尚未改动或重跑已锁定实验。

1. **先检查“有用的差异有没有传到模型”。** 新开一个 SkillOpt 适配对照，保持训练题、起点、模型、普通修改、验证规则和预算相同，只把跨轮提示中的分数恢复为原始单位并显示变化量。若要展开稳定成功案例的轨迹，另设一组，单独报告增加的输入 token。原结果保留。这样可以判断我们是否低估了基线。
2. **再检查“改文字有没有真的改变决策”。** 同一批 design 题上同时记录文字是否改变、实际动作是否改变、有效题数和每道题分差。对一条 LS 建议，要求事先指出一个具体选择会在什么条件下改变。对 CS，再指出现有三个成员里谁已经能处理这些题。若只是换个程序写法，增加轮数未必有帮助。
3. **最后检查“这种改变能不能再出现”。** 对冻结的初始版、中间版、最终版，用相同预算从头写程序，在独立监测题上画三条信息，分别是当时保留的验证成绩、重新写程序后的均分和各次分数范围。最终测试集留到方法定好后使用。比较 set 时还要和同一起点、独立优化的三个文档、同批候选按个人成绩取前三分别比较，并单列事先挑一个 skill 的成绩。

最值得先做的是第 1 步。它成本低，且直接关系到“比较是否公平”。第 2 步和第 3 步再区分两种解释，一种是新文字根本没改变可观察的决策，另一种是决策确实改变了，但换一次生成过程收益就消失了。

