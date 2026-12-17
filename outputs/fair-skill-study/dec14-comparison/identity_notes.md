# Does matching the three searches to the right skill matter?

Run `python3 -B identity_check.py` from this directory. Use `--json` for all seed and problem rows. Use `--all` to require both added methods to have finished. When using the copy under references, set `SKILL_S_RESULTS` to the results directory. This script reads only saved scores and metadata, runs no generated code and makes no model calls.

## The question

A single skill can lead to different programs on different searches. Choosing each map's winner after scoring three skills can give a positive gain even when the association between a skill and its programs is broken. How much does matching the same skill across searches change this gain?

For each seed and problem there are three skills, three searches per skill, and 40 test cases per search. Suppose the original groups are A1–A2–A3, B1–B2–B3 and C1–C2–C3. Keep the first search fixed. In the second and third searches, independently reassign the three complete programs to groups A, B and C. One possible group is now A1–C2–B3. All 40 scores belonging to each program stay together, including failures. This retains every observed program and map. It removes the requirement that the three programs within a group came from the same skill.

There are six assignments for each of searches 2 and 3. Enumerate all 36 equally weighted combinations, including the original grouping. Keeping the first search fixed removes only a redundant renaming of all three groups. The statistic is additive over seeds and families, so averaging their exact null means gives the exact overall expected value under this shuffle.

## What the columns mean

- **Observed gain** equals the mean of the best three-search average on each case minus the best single skill's mean on that problem. Each problem uses a separate best skill. Both choices can see the test scores.
- **Shuffled** gives the same gain averaged over all 36 assignments. Recompute the best single group after each reassignment.
- **Excess** is observed minus shuffled. Positive values mean that keeping programs grouped by their true skill increased measured complementary gain relative to regrouping those same programs randomly.
- **Redraw** gives a second check. Use two searches to choose a winner for each case or a single winner for its problem. Score both on the third search, sharing ties equally. Rotate the held-out search and report the average difference. The expected difference under the shuffle is zero because the held-out program is uniformly paired with the two-search winner. This still uses earlier scores on the same test cases. It cannot assess blind retrieval.
- **Clean excess** uses only seed–problem blocks in which all methods being shown, including the starters, have zero failures or timeouts. A block is 40 cases with nine program scores each. All methods lose the same blocks. The available blocks can change as the two new methods are added. This is a sensitivity analysis. Main results retain every failure.
- **Centered excess** removes overall performance differences before comparing the shapes of the score profiles. Within each group, subtract the group’s own mean on those 40 cases from each case score. Compare the mean maximum of these centered profiles against its shuffled mean. Centering each program before averaging gives the same quantity. This can highlight recurring preferences for particular cases, but severe penalties can also inflate deviations elsewhere. It is ineligible as a replacement for the actual score.
- **+seeds** counts seeds with positive excess. **LOO range** shows the six means obtained by leaving out each seed once. It is a sensitivity range, not a confidence interval.

## Reading the original comparison

The following results use all six existing seeds and the same 120 test cases. They can be reproduced before or after the added methods finish.

| Method | Observed gain | Shuffled | Excess | Redraw |
| --- | ---: | ---: | ---: | ---: |
| Initial A, B, C | 0.4271 | 0.2546 | +0.1726 | +0.3327 |
| Skill-S Full | 0.6484 | 0.4283 | +0.2201 | +0.5007 |
| SkillOpt | 0.3692 | 0.2270 | +0.1422 | +0.8987 |

Each method has positive excess on six of six seeds, including the untrained starters. Skill-S exceeds SkillOpt on this diagnostic in four of six paired seeds and the starters in three. The observed Skill-S excess is +0.3519 on TSP, +0.3158 on CVRP and −0.0074 on online bin packing. The starter set already has +0.3618 on TSP and +0.1559 on CVRP. The largest change from the starters comes from CVRP.

In the original comparison the 703 CVRP and 803 TSP blocks contain failures. Excluding those two blocks from every method as a sensitivity check gives a redraw gain of +0.5268 for Skill-S and +0.3078 for SkillOpt. Including them reverses that ordering. In particular, SkillOpt's seed 703 redraw gain was +4.130 across all three problems. A large gain can arise because the per-problem policy failed on a new draw.

## Limits

This is an exploratory reanalysis of a reused panel. A random reassignment is a valid noise-only model only if program assignments to skill identities would be exchangeable under that hypothesis, conditional on each draw’s programs. The actual program pool was produced by the skills, with seed, slot and prompt dependencies. Reassignment also changes overall differences in program quality and the best fixed group. The shuffled value is a diagnostic benchmark. Dividing it by the observed value cannot identify the percentage of gain caused by noise. The 36 assignments are not 36 new experiments. No significance test or independent replication is claimed.

## Direct control with exactly the same starter text

The three starter texts are identical across the six training seeds. This permits a second check using archived final-evaluator searches for the untrained initial set. There are 54 distinct search tags, from three texts, six seeds and three draws. The 324 underlying draft requests have distinct request seeds. Different requests can still produce identical code.

Take seed IDs 701, 702 and 703 as an example. Each contributes one group of three searches per problem. We use nine searches per problem in every comparison.

- **Repeated** uses A from 701, A from 702, and A from 703. Compute the set score and gain. Repeat with B only and with C only. Average those three results.
- **Mixed** uses A from 701, B from 702 and C from 703. Include all six assignments of A, B and C to those three seeds and average the six results.

Within each comparison, all three groups use distinct seed IDs. Before taking maxima, each archived search has exactly the same weight in the two conditions. Repeat with every combination of three IDs from the six. There are 20 overlapping combinations. These reuse searches and cases extensively. They are descriptive resamples, not 20 independent replications.

| Assignment | Raw mean | Set score | Fixed | Gain | Redraw gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| A, A, A | 8.5922 | 8.7791 | 8.7030 | 0.0761 | −0.0077 |
| B, B, B | 7.4005 | 8.0189 | 8.0189 | 0.0000 | 0.0000 |
| C, C, C | 8.4132 | 8.7192 | 8.6785 | 0.0407 | −0.1229 |
| Repeated, equal weights | 8.1353 | 8.5057 | 8.4668 | 0.0389 | −0.0435 |
| Mixed, equal weights | 8.1353 | 9.3253 | 8.8866 | 0.4387 | +0.3105 |

For each problem, compare the same nine-search budget. The gain difference, computed before rounding, is +0.8214 for TSP, +0.3778 for CVRP and zero for online bin packing. Overall it is +0.3997. The difference across the overlapping triples ranges from +0.321 to +0.492. The redraw gain difference is +0.3541 overall, with −0.1487 on online bin packing. The latter matters since some choices can get worse on the next search.

These comparisons use **untrained starter texts**. They support the motivation that different instructions can cover cases better than repeating one instruction, even with the same number of searches. The result cannot establish that training found this diversity, that the agent could route unseen cases correctly, or that different instructions always help. Each starter also occupies a fixed original slot, so model sampling seeds were not crossed with every text. The mixed score here differs from the archived initial score because here three different seeds are used together. The primary benchmark always keeps its original same-seed groups.
