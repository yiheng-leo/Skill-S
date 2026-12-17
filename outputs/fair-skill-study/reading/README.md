# Skill-S 研究笔记

[版本与回退目录](../VERSIONS.md) · [逐行改版报告](../forward-study/report-zh.pdf) · [新题复验](../confirm-study/report-zh.pdf) · [803 错在哪](confirmation-loss.md) · [换掉一条还能做好吗](../resilience-study/removal.md) · [第三次机会比较](three-chances.md)

**先看 [4 页图解](literature-guide.pdf)，再看 [训练曲线](training-paths.md) 和 [三次机会怎样分](third-slot.md)。** 如果只想知道方法是否有效，要看正式比较里同起点、同预算的测试成绩。这里有不少笔记是为了找原因写的，小例子和训练成绩都不拿来代替正式比较。

[同一起点实验的中文报告](results-guide.pdf) · [早期 wiki、程序步骤和两次验证](development.md) · [先选 skill 再写代码](train-choice.md)

[保存旧程序或重新实现](retain-code.md) · [CS 和 LS 留下了什么](role-value.md) · [数值复核包](../Skill-S-numbers.zip)

[改选择规则的六次重跑](../stable-study/README.md) · [96 道新题怎么用](deployment-check.md) · [GEPA 和反复出现的胜场](deep-gepa.md) · [更精确的 SkillOpt 分数反馈](next-native.md)

## 我们究竟想证明什么？

一条 skill 是一份设计指导。agent 读这份文字，为 TSP、CVRP、bin packing 分别写程序。一份 TSP 程序要处理许多张地图。我们希望学到一个小 set，有的成员擅长 A 做差的题，换一批新程序后仍有这种分工。

1. **为什么需要 set？** 就算知道问题叫 CVRP，甚至知道地图是哪种分布，每张地图上表现最好的规则仍可能不同。看 [英文稿图 1](../paper/main.pdf#page=2)。这张图是手写程序的动机示例。正式训练的第三个问题改用 bin packing。
2. **会不会只是多试几次？** 给三次机会，比较用 A 三次和分别用 A、B、C 一次。进一步固定头两份，第三次分别重用 A、重用 B、试 C。[对照一](equal-draws.md) · [对照二](third-slot.md)
3. **换代码后还有用吗？** 先看前两次写出的程序，在同一张图上决定选哪条 skill，再只看它第三次写出的程序。轮流留一次出来。[分析方法](../paper/measurement.tex) · [先前结果](noisy-selection.md)
4. **提前能不能挑对？** 逐题跑完再挑最高分能测 set 的潜力。在到达之前不知道下一件物品是什么时，这个办法无法直接指导实际选择。[下一步怎么验证](reviewer-check.md)

## 精读时带着问题看

| 想知道什么 | 先看哪一篇 | 我们据此做了什么 |
|---|---|---|
| SkillOpt 怎样改 skill，怎样决定留不留？ | [SkillOpt](deep-skillopt.md) | [对照是否公平](protocol-audit.md) · [小数显示有何影响](baseline-sensitivity.md) |
| EoH-S 训练一组程序。哪一张图才是收敛曲线？ | [EoH-S](deep-eoh-s.md) | [保留下来的 set 和训练目标分别画](training-paths.md) |
| 怎样从通用思路得到各问题的程序？ | [MTHS](deep-mths.md) | [为什么保留文字](why-skills.md) |
| 搜索时找到一次好程序，能不能重复？ | [AutoSECO](deep-autoseco.md) | [部署时重新写程序](equal-draws.md) |
| 第三条真的有必要吗？ | [DivSkill-SQL](deep-divskill.md) · [重复抽样和混合分配](deep-repeated.md) | [第三次机会的实际对照](third-slot.md) |
| 一次改进解决了哪些题，又丢了哪些？ | [SkillGen 与 skill 使用研究](deep-verification.md) | [逐轮净变化](turnover.md) |
| 需要更长的 inner loop 吗？ | [SimpleEvol](deep-simpleevol.md) | [第二版程序的实际作用](draft-check.md) |
| 一条文字只要符合格式就够了吗？ | [CRANE 与类型约束](deep-constraints.md) | [风险公式](rule-check.md) · [全文回显](text-integrity.md) |

## 如果分数不涨，先看哪一层？

另外两篇精读分别讲 [如何检索 skill](deep-retrieval.md) 和 [怎样让 skill 和 agent 一起进步](deep-skillforge.md)。

- **失败未被发现。** [一个问题上两次全错，为什么还会进入最终 set](feasibility.md)。
- **CS 收到的例子。** [反复出现的难题](hard-cases.md) 与 [换一批提示例子的离线重算](feedback-replay.md)。只换了回看哪些旧记录，没改变任何提案。
- **允许的动作。** [bin packing 有多少提升空间](packing-headroom.md) 与 [两种文字规则会不会采取相同行动](packing-rules.md)。手写控制例用于查原因，和两批正式测试题分开。
- **agent 写出的程序。** [第二版程序](draft-check.md) · [旧实验中的实现失败](replay.md)。文字不同、程序不同、最后成绩不同，是三个需要分开检查的问题。
- **结果怎么写。** [研究定位](novelty.md) · [审稿人会问什么](reviewer-check.md) · [英文稿](../paper/main.pdf)

## 找原文

[论文优先级](priority.md) · [skills 的发表记录](venue-skills.md) · [算法设计的发表记录](venue-algorithms.md) · [skill 曲线](skill-training-curves.md) · [算法曲线](algorithm-training-curves.md) · [算法组合与选择](program-portfolios.md)

带有“第一批”“301–303”“101–103”的段落是写作时的阶段记录。不同训练起点、测试题和 benchmark 的分数不能横向拼表。为方便核对，各精读笔记内直接链接原文、图表或源码。
