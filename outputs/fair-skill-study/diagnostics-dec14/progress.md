# Skill-S  ·  Meeting follow-up
Updated 15 Dec 2026, 10:14 HKT. Last model receipt at 10:05:53 HKT. Reopen this file for a new snapshot.

## 1. How reliable is one skill evaluation?

The evaluator replayed 18 saved programs. All 720 scores matched, including failures. The checks below ask what changes when the agent **writes fresh code**.

| Step | Check | Returned model calls | Status |
|---|---|---:|---|
| P0 | Why did the curve look flat? Compare 1, 2, 5, 10 and 20 drafts. | 1,800 / 1,800 | Complete |
| P0 | Change one sentence. Keep draft 1 fixed, then test longer runs. | 690 / 690 | Complete |
| P1 | Repeat the original and clearer skill on the same 24 seed pairs. | 288 / 288 | Complete |
| P1 | Check whether worked examples prevent bin packing errors. | 192 / 192 | Complete |
| Inner | Extend the final skills to H10 | 1,296 / 1,296 | Complete |
| Inner | Give the agent the best draft instead of the last one | 1,219 / 1,219 | Complete |
| Inner | Extend trained Skill-S to H20, then replay every draft | 810 / 810 | Complete |
| Inner | Can a clearer task or an earlier good draft help the agent recover? | 480 / 480 | Complete |

Each extra draft is one model call. Identical responses reused in the comparison of parent drafts do not count as new model calls.

For each problem, how many of the 24 programs made **all the intended decisions** on 12 cases?

- **TSP** went from 18/24 to 24/24 when we clarified the instructions.
- **CVRP** went from 24/24 to 24/24 when we clarified the instructions.
- **Bin packing** went from 12/24 to 14/24 when we clarified the instructions.

## 2. Are the training comparisons fair?

All methods in each comparison use the same starting text, the same cases and the same three seed IDs. A completed training run saves the final skill texts. Fresh evaluations then measure those texts on 120 cases for that seed.

| Step | Comparison | Training runs saved | Evaluated on new cases |
|---|---|---:|---:|
| P2 | One simple starter, 36 opportunities, four methods | 12 / 12 | 12 / 12 |
| P2 | Use all 36 on one chain for each baseline | 9 / 9 | 9 / 9 |
| P3 | Double the budget to 72, four methods | 12 / 12 | 12 / 12 |
| P4 | Minimal starter, Skill-S and SkillOpt | 6 / 6 | 6 / 6 |
| P4 | Detailed starter, Skill-S and SkillOpt | 6 / 6 | 6 / 6 |

The table excludes nine unchanged starter checks. A zero in the training column means no full run has been saved yet. Each run consists of many proposals. The final comparison uses all scheduled seeds.

### Latest completed Skill-S generation per starter

- **simple** · seed 91501 at generation 11, seed 91502 at generation 11, seed 91503 at generation 11
- **minimal** · seed 91501 at generation 5, seed 91502 at generation 5, seed 91503 at generation 5
- **A-strict** · seed 91501 at generation 5, seed 91502 at generation 5, seed 91503 at generation 5

Generation 0 builds the initial set. Generation 5 reaches 36 evaluations. Generation 11 reaches 72.

**Recorded usage** · 25,911 successful model calls and 73,517,947 tokens for this study. Includes training, diagnostics and new evaluations. A shared response counts only once.

**Storage** · 66.4 GiB available. New requests pause if resources are under pressure.
