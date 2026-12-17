# Skill-S 版本和回退记录 · 2026 年 12 月 13 日

**继续做实验时，先找“逐行改版”。** 这是和 SkillOpt 均分最接近的那一版。保留“整段改版”作为扩大搜索范围的备选，同时保留没有训练过的三条初始 skill。暂时没有可以称作稳定胜过 SkillOpt 的版本。

工作目录为 [fair-skill-study](.)。备份另存于 Research 下的本地版本目录 (local archive)。两处都保留校验文件。只在本地保存，不要将私有实验材料和模型输出直接发布。

## 以后说哪个名字，指的是哪一版？

| 名字 | 对应目录和编号 | Skill-S | 同场 SkillOpt | 初始 set | 适用场景 |
|---|---|---:|---:|---:|---|
| 结构化版 | neutral-study，301–303 和 401–403 | 9.849 | 9.976 | 10.062 | 对照早期写法 |
| 全文重写版 | free-study，同上 | 10.124 | 9.976 | 10.062 | 保留结果。入选的 18 份中有 7 份被截断，不作为主要证据 |
| 换程序再选版 | stable-study，同上 | 10.019 | 9.976 | 10.062 | 重点检查选人规则 |
| **逐行改版** | **forward-study，501–503 和 601–603** | **9.762** | **9.769** | **9.905** | 首选回退。每次最多改三行，全部六次差距在 0.5 分以内 |
| 整段改版，开发 | mechanism-study，沿用 501–603 | 9.940 | 9.769 | 9.905 | 六次领先。两次只有文字位置变了，生成程序的随机种子随之改变 |
| **整段改版，复验** | **confirm-study，701–703 和 801–803** | **10.070** | **10.504** | **10.421** | 这次把保留的初始 skill 固定在原位置。只赢一次，且那次三条文字都没变 |

以上每行六次训练。每行共 240 道不同测试题，TSP、CVRP、online bin packing 各 80 道。相同编号共用测试题。不要合并为多次独立复验。每条 skill 每道题先平均三次重新写代码的结果，再从三条里挑最高的，最后对题目取平均。参考算法得 0 分，越高越好。测试时允许知道成绩再选。只有在同一行才能直接比较两个方法。

## 训练完后可以试的两种选法

回看版与后备版的记录 (local archive) · [自动挑三条的代码](resilience.py) · [第三次机会留给谁](reading/three-chances.md)

- **回看版 max_only** 从所有提出过的候选中重新挑三条。使用 701–803 的训练记录和题，10.282，对手 10.504。
- **后备版 hold_one_out** 看轮流拿掉一个成员以后还剩多少分。用同一批记录得 10.298，对手 10.504。比原版高 0.228 分，其中 0.212 分在回看版里已经出现。两组差别不能全部归给后备能力。
- 两者都是看过测试结果以后安排的开发实验。最终用到的文字都是自动生成或原来的起点。只按训练数据选三条。最强的开发结果来自整段改版 501–603 重新选择的 9.991，同场 SkillOpt 9.769。这不构成独立胜出。
- 旧请求的前缀在补测中继续使用。分开核对新旧账本时用 [resilience_costs.py](resilience_costs.py) 的 --check。后续实验用新目录和新标识符。

## 复用哪个代码？

- 逐行改版的训练入口是 [forward_skill.py](forward_skill.py)。复现实验设计先读 方案 (local archive) 和 中文报告 (local archive)。后续训练沿用新版的固定位置规则，若改了则注明与历史记录的区别。
- 整段改的操作在 [mechanism.py](mechanism.py) 的 author。训练代理自动提案和修改文字，人不在中途改 skill。独立复验用 [confirm_skill.py](confirm_skill.py) 和 [confirm_run.py](confirm_run.py)。中文复验报告 (local archive) · [独立复核](reading/confirm-review.md) · [803 的损失和回退规则](reading/confirmation-loss.md)
- 双方共用的起点在 [neutral-study/common.json](neutral-study/common.json)。每条是独立的通用说明，按能看到的输入和可选动作决定做法。已有处理距离、容量和单件到达的分支。没有把文档预设成三个题名章节。起点本身包含先前积累的知识。
- 每批最终文字示例 (local archive) 里的 docs.set 对应 Skill-S，docs.native 对应 SkillOpt。编号 803 可沿 训练记录 (local archive) 查每条候选的文字、来源、训练分数和留下的程序。最终 skill 的版本要和训练编号、测试位置一起保存。
- SkillOpt 用 [微软公开代码](https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60) 的训练器和接受规则，接入两边共用的程序评估流程。501 以后用于跨轮比较的反馈显示六位小数。每次训练每种方法 36 次评估机会。模型请求数、token 成本不同。跨版本比较要用对应的 账本快照 (local archive)。

## 为什么这样改？

1. [EoH-S](https://arxiv.org/abs/2508.03082) 启发了对一组互补成员的搜索。LS 改一条已有的 skill，CS 看整组还缺少什么。我们进化的是给 agent 看的指导，最后重新生成程序测它。
2. [GEPA](https://proceedings.iclr.cc/paper_files/paper/2026/hash/0e9e708b6f48e14fd0ac29e167413f76-Abstract-Conference.html) 启发了按具体题目挑下一条要改的 skill。这里还要求它较差的那份程序也胜过其他成员较好的那份。它只影响优先改谁。最后留下哪三条另算。
3. 我们增加了换程序检查。每条训练两次，先按一份程序选出这道题上最好的成员，再用它的另一份程序记分。最后用常规表现和换程序表现各一半。还有一个优先条件，尽量少选写程序时出现运行错误的成员。
4. 逐行改版的 48 次 CS 中，30 次都瞄准 bin packing，其中 18 次改了文字却没有改变放置动作。整段改版让 CS 轮流看三个问题，也允许一次替换一个完整步骤。副作用是容易删掉关键计算。
5. [WikiSkill](https://arxiv.org/abs/2608.27454) 的共享笔记思路只用于[早期试验](reading/development.md)。它让两批旧版均分各提高约 0.99 和 0.25，仍低于当时的 SkillOpt。现在没有共享 wiki、experience cards 或经验树。

## 怎样安全地退回？

把备份当作历史记录。继续改法时用新目录，记录原始版本、改动、三个起点、训练编号、测试题组、预算和模型参数。不要覆盖旧的 state、frozen、scores 或 costs 文件。已用来诊断问题的两批题只适合开发。新的主张需要另留新题。

在 备份目录 (local archive) 内运行下面的命令，前三条只核对文件和分数。最后两条解压到两个新目录，遇到同名目录会停止。

```sh
python3 -B restore.py base
python3 -B restore.py replication
python3 -B verify_results.py
python3 -B restore.py base --into ~/Documents/Research/Skill-S/reproduction/recovered-base
python3 -B restore.py replication --into ~/Documents/Research/Skill-S/reproduction/recovered-replication
```

base 包含 301–603 的五个版本，replication 包含 701–803 的确认实验和后续筛选对照。两个包可单独解压。历史脚本涉及本机路径，离线复算用 verify_results.py，训练环境另行配置。压缩包包含研究脚本、起点、训练历史、最终文档、题目和逐题成绩。没有密钥、完整请求缓存、私有依赖仓库、推理服务或 WebAssembly 运行环境。恢复旧结果与重新调用模型是两件事，即使输入一致，重新生成的程序也可能变化。

