# Skill-S | Questions to answer before an ICML submission

**14 December 2026.** These are follow-up analyses on existing records. They were designed after seeing some original results. The pre-existing 120-case panel is shared across all six runs. It is useful for comparison, while a new panel remains necessary for confirmation. Additional reading is in [the skills review](skill_reading.md) and [the solver selection review](portfolio_reading.md).

## 1. Why train three skills if we can just ask the same skill three times?

Run three searches per routing problem, with two drafts per search. Compare complete routes on each map. Using one search from each trained Skill-S member scores **14.532** on TSP and CVRP. Using all three searches on one member chosen from the 12 selection cases scores **13.579**. Even granting the repeated strategy the best single member per problem after seeing all 40 test cases only reaches **13.586**. The advantage over that stronger control appears on all six seeds. Both strategies use three generated programs. Their token counts and execution times can differ.

The mixed estimate averages all 27 ways to pick one available search per skill. It never picks the best of those 27 combinations. Using the same draw index for all members gives 14.532 as well. This test uses the fact that a driver can compare two planned routes before leaving. An online bin packing policy cannot inspect the rest of the stream. See [protocol](budget_plan.md) and [analysis](budget_check.py).

## 2. Did training create the difference, or did the initial skills already help?

The starting texts already differ in meaningful ways. In a control using their old outputs, repeating identical starting text three times gave **0.039** complementary gain. Using A, B and C gave **0.439**. Each side had nine searches per problem and the same average raw program score. The 20 overlapping groups of three seeds reuse data. They are not independent trials. See [method and caveats](identity_notes.md).

One test isolates selection from proposal generation. Take the same six first-generation candidates. Pick three on one search over 84 design cases, then evaluate those three on the other search over 36 selection cases. Reverse the search roles and average within seed. No final test examples are involved.

| Choice among the same six | Set score | Gain |
|---|---:|---:|
| Keep the original A, B, C | 9.122 | 0.280 |
| Three strongest individual means | 8.810 | 0.150 |
| Highest average of the per-case winners | **9.184** | **0.406** |
| Highest expected coverage if one member is removed | 9.065 | 0.266 |
| Improve the bottom fifth, then break ties by overall score | 9.184 | 0.406 |

Joint choice led individual ranking on all six seeds but beat leaving the three starters alone on just one seed, tied on four and lost on one. This is a development replay of simplified selectors. Proposals were generated in the original system, so it does not tell us how new training paths would evolve. See [selection pilot](selection_pilot.md) and [code](selection_pilot.py).

**Next decisive comparison.** Freeze two starting conditions, the existing strong pseudocode and a short knowledge-only version with no specific constants or program fragments. Give all four methods the same starting text within each condition. Compare improvement over the corresponding initial set in addition to final quality. This checks how much knowledge is learned. This new training comparison has not been run.

## 3. Can we actually use rare wins?

On run 802, removing s04 costs **0.352** points of hindsight CVRP score across the 40 maps. The policy that selects a single skill per problem from earlier validation chooses s12 with or without s04, so its loss is **0**. A rare win reveals potential. An agent still needs a usable decision rule.

The validation-based policy scored 8.866 on the three-problem Skill-S panel. Replacing it with the five most similar training examples reduced this to 8.775. Even after allowing all three skills to write code and then using those programs’ 12 selection scores, the simple per-problem rule scored 8.998, versus 8.925 using neighbors. Keep three stages separate.

- **Before generation**, choose a skill using only the instance and prior training evidence.
- **After generation**, use all generated programs’ selection-case records to choose one program on new maps.
- **After execution**, compare valid routes. Report all solves and their cost.

[Removing a solver and rebuilding the selector](https://www.cs.ubc.ca/~kevinlb/papers/2012-SAT-EvaluatingSolverContributions.pdf) motivates [this control](member_check.py). [Gao et al., ICML 2025](https://proceedings.mlr.press/v267/gao25l.html) motivate testing a second solver when the first choice is uncertain. Our cost curve uses simple fixed budgets. The selection thresholds of any later adaptive method should be fitted using development instances alone.

## 4. Why are we still tying Best Fit?

Only 8 of 40 online streams have Best Fit already meeting the volume lower bound. That leaves 32 unresolved by this bound. Allowing an offline reordering saves at least one bin on 24 streams. Those reorderings are illegal online and do not imply a deployable gain.

I tested 44 deterministic scoring rules on the saved design streams. A shortlist chosen using design scores and then ranked on selection retained Best Fit. A different rule gives a bonus for leaving at least half the bin empty. It saves bins on 4 of 40 test streams and uses more bins on 32. A hindsight set including this rule could look better even though it is dangerous to apply blindly. This diagnostic used no LLM and does not enter the main comparison. See [packing controls](packing_plan.md) and [code](packing_check.py).

The lower fifth of all scores was zero for every selector in the first-generation pilot. Mixing raw family scores can put an entire problem with many ties into the bottom tail. Look at each problem separately before adopting a tail objective.

## 5. What should change in Skill-S?

I checked every proposal in the original six full training histories. In the table a repeatable improvement means the weaker of a candidate’s two searches beat the strongest of all six previous member searches on at least one of the same 36 selection instances. This is a strict diagnostic, not the training objective.

| Operator | Proposed | Repeated prior text | Improved at least one case repeatably | Survived that round | In final set |
|---|---:|---:|---:|---:|---:|
| LS | 24 | 4 | 4 | 4 | 4 |
| CS | 30 | 6 | 2 | 3 | 2 |
| LR | 18 | 3 | 5 | 4 | 4 |
| SYN | 18 | 3 | 5 | 4 | 3 |

The operators used different parents and generation slots. These counts cannot establish causality. In particular, CS may provide useful parents for later operators. None of the 90 candidates met the strict improvement condition on bin packing. [Recompute the counts](operator_check.py).

**First method change to test.** Give CS two or three *recurring* weak design cases and a short description of what all three members do on them. Ask for a single change to the decision rule, plus when that change should apply. Reject text duplicates before spending a second full evaluation. Include the extra proposal tokens and cap retries. Compare this with unchanged CS while holding the other operators, the initial set, the prompts for writing code and the total opportunity cap fixed. Require evidence that a gain transfers to newly generated programs. Do not hand-edit intermediate skills.

Residual learning of complementary skills has precedent in [DivSkill-SQL](https://arxiv.org/abs/2605.21792), and [Hydra](https://cdn.aaai.org/ojs/7565/7565-13-11095-1-2-20201228.pdf) optimizes solver portfolios. A stronger research question is whether complementary guidance continues to produce useful differences when an agent generates fresh programs under a fixed budget. The paper should not claim to be the first use of skills for algorithms.

## 6. What would make the comparison persuasive?

- Keep the present comparison labelled as an adaptation with a common evaluation cap. The Trace2Skill error analyst can inspect a recorded case and its code, but cannot execute proposed repairs. EvoSkill can reuse identical programs. Report realized opportunities, edit counts, independent generations and attributed tokens.
- Report raw failures and totals. Report the same-instance repeatability test separately from blind choice. [Cameron et al., IJCAI 2016](https://ijcai.org/proceedings/2016/107) document the bias that occurs when measuring portfolios with noisy winners.
- For a confirmatory study, freeze the method, baseline adapters, score definition and routing rule before opening any fresh cases. Use the same training and testing seeds for all methods in each comparison. Account for both training-seed and instance uncertainty. Six training seeds sharing 120 cases do not create 720 independent test cases.
- Keep the next experiment focused. An improvement over a repeated strong single skill at equal search cost is evidence for complementary guidance. An improvement over the initial three-skill set tests the discovery method itself.

## 7. Is the finding sensitive to six seeds or particular maps?

Use [the uncertainty check](uncertainty.py). In each of 10,000 resamples, draw six seed IDs with replacement, and independently draw ten cases with replacement in each of the twelve problem × size × condition groups. Apply exactly the same weights to every method, keep all nine program outcomes of a case together, and recompute both the hindsight winner and the best fixed member per family. The analysis uses the crossed resampling idea from [Owen (2007)](https://arxiv.org/abs/0712.1111). These draws measure sensitivity within the observed sample. They do not add training runs.

Skill-S minus SkillOpt is +0.370 for the main score. Excluding any one seed leaves a positive difference from +0.188 to +0.463. The central 95% range of the paired resamples is [+0.034, +0.828], but the six-seed paired t interval in the main report crosses zero. The exact sign-flip check under an exchangeable-sign null gives a two-sided value of 0.0625. For gain the corresponding value is 0.09375. Interpretation depends on assumptions and sample size. Retain the cautious main conclusion.

For blind choice the average difference is +0.316. Dropping one seed at a time moves it between −1.266 and +0.785. There is no support for a robust blind-choice advantage. The original panel has been inspected during development. All analyses in this note are exploratory.
