# How reliable is a skill score?

An offline replay of the **three unchanged starting skills**. No model calls. R counts independent searches per skill. Each search has two drafts per problem, with the better valid draft chosen on 28 design cases.

## How much does the score move?

Each entry is the sample standard deviation of the 18 search means on the same 12 selection cases. Larger numbers mean the score varies more across searches.

| Problem | A | B | C |
|---|---:|---:|---:|
| TSP | 0.904 | 2.528 | 2.410 |
| CVRP | 0.000 | 0.000 | 0.000 |
| Bin packing | 0.000 | 1.677 | 0.000 |

Skill B on TSP produced **9.293 points 16 times and 1.475 points 2 times**. All 18 searches returned valid scores. On CVRP each starter reproduced its own score vector on every search.

In both low-scoring TSP programs (701 draw 1 and 802 draw 3), the agent simulated the future route only at the depot and otherwise used nearest neighbour. B specifies this restriction only for problems with demands. Both programs included `if current == depot`, absent from the other 16. This is a post-hoc example of a specific instruction error. It cannot explain all search variation.

## Can we identify a good skill with fewer repeats?

Split six seed IDs into two groups of three. Use R of nine searches per skill on one side to pick one skill per problem using its 12 selection cases. Check that choice against the **other nine searches**, using both the same selection cases and 40 separate test cases per problem. Average every subset and all 20 directed splits. No seed crosses sides within a split.

| R | Rule | TSP score error | TSP rank match | TSP test winner | TSP test loss | All problems test score |
|---:|---|---:|---:|---:|---:|---:|
| 1 | mean | 2.177 | 81.7% | 48.3% | 0.287 | 8.668 |
| 2 | mean | 1.599 | 73.2% | 41.7% | 0.352 | 8.646 |
| 3 | mean | 1.352 | 74.7% | 39.3% | 0.369 | 8.640 |
| 5 | mean | 1.116 | 80.4% | 33.6% | 0.423 | 8.622 |
| 9 | mean | 0.925 | 83.3% | 30.0% | 0.507 | 8.595 |
| 3 | median | 1.160 | 90.0% | 53.3% | 0.246 | 8.682 |
| 5 | median | 0.836 | 91.7% | 55.0% | 0.231 | 8.686 |
| 9 | median | 0.836 | 91.7% | 55.0% | 0.231 | 8.686 |

- Score error is RMSE against the other nine searches on the same selection cases. Rank match compares each pair of skills there, excluding reference ties and counting predicted ties as half.
- Test winner is how often the chosen skill tops the other side's test scores. Test loss is the average gap from that winner, in points. Tied predictions split credit. The last column averages the three problem scores.
- The mean estimates expected score. The median ranks skills by a typical search and can overlook rare bad outcomes. Both rules are judged against held-out **means**. With one or two observations they coincide.

**Interpretation.** More repeats reduced average TSP score error on the same cases. Choosing a single winner for other cases and other seeds did not improve consistently. Rare poor searches cluster in a few seed IDs. A seed with a rare bad search on one side cannot also appear on the other. This small replay cannot identify the best repeat count. Compare the median with the mean prospectively and keep reporting failures.

**Set check.** Try retaining two of three starters. Choose the pair with the highest selection score after taking each case's best member, averaging repeats before the maximum. Mean test loss to the best pair in hindsight was R=1 0.338, R=2 0.259, R=3 0.206, R=5 0.155, R=9 0.154. This small proxy differs from the full outer selector.

## What actually happened during Skill-S Full training?

Across 648 draft pairs, 566 had identical scores on all 28 design cases. Only 298 had identical code. The second draft survived 22 times, including 9 repairs. All 108 candidate slots retained a requirement to follow pseudocode faithfully during revisions. For the same skill and problem, two separate searches differed by over one point on average on the 12 selection cases in 41/324 comparisons, or 39/322 with errors excluded.

**Limits.** One reused panel, fixed skill positions, six seed IDs and three starting texts. The splits overlap. Nine held-out searches are a noisy reference. New code was generated separately from training, but the same 28 design cases guided both sides. These checks cannot establish an optimal R for trained skills or an optimal draft depth. No test scores enter the selection rule.

Reproduce with `python3 -B archive_noise.py` in this directory. The JSON includes all family results and per-split TSP checks.
