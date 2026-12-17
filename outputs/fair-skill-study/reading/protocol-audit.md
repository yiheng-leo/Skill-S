# Skill-S 和 SkillOpt 的比较，公平到什么程度？

**两边共用起点、题目、写程序的模型和评估次数上限。** 可以比较这两套完整训练方案。结论应限于「在相同的起始 skills 下，哪套方案能找到更好的三条 skills」。本次只查协议、训练记录和请求参数，不看测试成绩。下方实测数字仅覆盖第一批训练（301–303）。

## SkillOpt 确实用了官方训练器

本地 16 个实验文件与锁定清单一致，SkillOpt 的 Git 版本也匹配。代码调用官方 `ReflACTTrainer`，保留反思、快速修改、慢更新和 meta-skill。三个起始文本分别训练，每条链有 1 次初评、8 次快速修改、3 次慢更新机会，最后直接取官方导出的 `best_skill.md`。每次写两版 heuristic 属于共用 evaluator，SkillOpt 仍会多轮修改 skill。

这是任务适配版。模型换成 DeepSeek V4 Flash，慢更新也要在 36 道选择题上过关（官方默认关闭这道检查）。每个新文本为每类问题写两版程序，用该类 28 题挑一版。SkillOpt 反思时，每批 40 题看到的是这些程序在各题上的反馈，同一个文本复用已有记录。**40 题不代表重新写了 40 次程序。**

依据见 [SkillOpt 论文图 2](https://arxiv.org/html/2605.23904v1)、[官方配置](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/configs/_base_/default.yaml#L80-L114)、`neutral-study/locked.json:2–20`、`native_baseline.py:110–229`、`fair_shared.py:193–215`。

## 三个会影响解读的区别

1. **次数上限相同，成本相差很大。** 每个 seed 上限 36 次。Skill-S 用 18 个候选位置，每个从头评两次。SkillOpt 三条链各 12 个位置，重复文本可能命中缓存。第一批三次训练合计如下。共享起点给双方各计一次，剔除最终测试。统计口径见 `cost_audit.py:153–182`，来源为 `calls/fair-neutral-{common,skills,native}/30*/`。

   | 训练方法 | 实际评估次数 | 模型调用总数 | 输入加输出 tokens |
   |---|---:|---:|---:|
   | Skill-S 结构化版 | 108 | 693 | 773,056 |
   | SkillOpt 适配版 | 106 | 1,316 | 3,977,754 |

2. **两边能改的内容和挑选方式不同。** Skill-S 固定模拟流程，改排序公式、权重等。选 set 时兼顾两次评估的平均和较差一次，联合看 84 道设计题与 36 道选择题。SkillOpt 修改整份文档，每条链单独过关。因此即使领先，也无法单独归功于 CS、LS 或互补选择。按个人成绩取前三的对照只改变最后一次选择。自由文本版另有 23/45 次提案触及 1,150 token 上限，应单列报告，保留原结果。见 `neutral_train.py:12–40`、`paired_train.py:52–103`、`neutral_compare.py:121–131`、`free_study.py:38–51`、`calls/fair-free/30*/s*/propose.json`。
3. **SkillOpt 慢更新可能看不清小改进。** 与参考算法打平也标为失败。连续分用 `(原分+100)/10000`，保留选优顺序，但官方慢更新提示只显示两位小数。原分从 +1 提升到 +10，两次都显示 PASS 和 0.01。逐题反思另有四位小数原分。正式报告要披露这点，另开对照检查提高显示精度的影响，不能直接推断它改变了胜负。见 `native_baseline.py:144–164`、[官方慢更新提示](https://github.com/microsoft/SkillOpt/blob/1729976294d07511131d391063da5fce22353d60/skillopt/optimizer/slow_update.py#L379-L382)。

## 「配对」具体指什么？

双方共享起始技能的第一次实现。最终测试时，按训练 seed、skill 位置、问题、重复编号和草稿编号给模型传相同 seed。抽查缓存请求与公式一致。位置相同不保证两个 skill 含义相同，服务端也不保证重现。后续训练各走自己的路径。

两批各有 120 道新题，每批三个 seed 共用一份。报告六个配对差值和两批各自结果，区间只解释这两份题上的波动。共 240 道不同测试题。每题先对同一 skill 的三次重新生成取平均，再从三条 skill 中选最好。这衡量看过答案后能达到的覆盖能力。若要声称实际可用，另报只靠训练阶段信息预选 skill 的成绩，并检查换一批生成代码后谁补谁还能否重现。

依据见 `neutral_harness.py:12–33`、`run_gap.py:101–125`、`fair_shared.py:84–88,110–120`、`assess.py:173–188`、`neutral_stats.py:37–43,199–252`、`policy_audit.py:28–33`。
