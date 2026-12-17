# 三份 skill 是否互补？

只看已经完成的两次比较。每个训练 seed 有三份 skill，每份 skill 在每个新 instance 上的分数先对三次新生成的 heuristic 取平均。下面的分数越高越好。第三次测试和正在训练的新方法没有参与这份分析。

| 在 120 个新 instances 上怎么选 skill | 第一批 Skill-S | 同批 SkillOpt | 第二批 Hybrid | 同批 SkillOpt |
|---|---:|---:|---:|---:|
| 用 selection 分数预先选一份，所有 instances 都用它 | −6.00 | 0.63 | −2.34 | −2.88 |
| 用 selection 分数预先选定 TSP、CVRP、bin packing 各用哪份 | −10.44 | −0.27 | 1.88 | 1.24 |
| 看完新实例的分数才选一份，所有 instances 都用它 | −4.62 | 1.80 | 0.01 | −2.34 |
| 看完分数再为每种问题选一份 | −2.49 | 3.44 | 3.66 | 3.88 |
| 每个 instance 都取分数最高的一份 | −1.32 | 4.66 | 4.83 | 4.76 |
| 上一行的分数中，最差 20% 的平均 | −11.80 | −0.79 | −0.46 | −0.48 |

每批有各自的新 instances 和代码采样。第二批的 Hybrid 从 SkillOpt 的候选中重新挑选三份 skill。每个方法都用自己选出的三份参加表中全部比较。selection 选择使用训练时留存 heuristic 在 36 个 selection instances 上的成绩，因此也会受到代码生成波动影响。后见选择使用新 instances 的已知分数，给出覆盖能力的上限。

**同一问题内部也存在互补。** 以第一批 Skill-S 为例，即使事后知道 TSP 该用哪份、CVRP 和 bin packing 各该用哪份，仍然从 −2.49 提高到 −1.32，因为同一问题内部换成另一份有时更好，差 1.18 分（按未四舍五入的数计算）。第一批 SkillOpt 的这个差为 1.21 分。第二批 Hybrid 与同批 SkillOpt 分别为 1.17 和 0.88 分。

**哪种方法更互补，结果没有一致支持。** 若按逐实例三选一相对事后最好单份的提升衡量，第一批是 Skill-S +3.31 对 SkillOpt +2.85，相差 +0.46 分；按 training seed 和 instance 配对重抽样的探索性 95% 区间为 [−1.97, +2.27]。第二批是 Hybrid +4.81 对 SkillOpt +7.10。增益大的一个原因可能是该方法最强单份的起点更低。困难 instances 上也应比较绝对成绩：原 Skill-S 在第一批最差 20% 比 SkillOpt 低 11.01 分，第二批两者仅相差 0.02 分。

**换一次代码，谁赢会不会变？** 还有一个检查：对同一 instance，用两次代码采样来选 skill，再测第三次采样的分数，把三种轮换取平均。第一批 Skill-S 得 −11.28、SkillOpt 得 0.19；第二批 Hybrid 得 −0.44、SkillOpt 得 −0.42，均低于使用完整三次成绩事后挑选得到的分数。这衡量选择能否跨代码采样重复；它需要先在这一 instance 上尝试各份 skill，实际部署时仍有额外成本。

共有 3 个配对的 training seeds。重抽样在每次抽样中同步抽取两方法的 seed，又按问题、分布和规模同步抽取相同的 instance，维持两个方法看到相同数据；固定已经生成的程序，未模拟其他模型或训练预算。最差 20% 是每方法每个 seed 各自最低的 24 道题，再对 seeds 取平均。第二批 Hybrid 相对 SkillOpt 的 set 均分差 +0.06 分，纳入 seed 和 instance 的探索性区间是 [−1.03, +1.25]。由于只有三个 seed，这些区间只适合描述稳定程度。原始逐实例增益、各 seed 分差，以及程序从哪些 selection slots 选 skill，均保存在 [诊断数据](complement-diagnostic.json)；[复算代码](complement_readout.py)。
