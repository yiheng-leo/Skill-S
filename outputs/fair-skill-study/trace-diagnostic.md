# One skill can produce two very different programs

This retrospective used saved scores on design and selection instances from the December 11 experiment. It made zero model calls and read zero audit scores. The candidate pool consisted of texts shortlisted previously, so these observations describe that pool.

For one text and one problem, we compared two programs written independently by the same agent. We picked the program with the higher mean on eight design instances and checked whether it also did better on 12 separate selection instances of the same problem. There were 34 combinations of training seed and text and three problems, yielding 102 program pairs.

| Scope | Same winner | Winner reversed | Tied on design |
|---|---:|---:|---:|
| All 102 pairs | 75 | 6 | 21 |
| 74 pairs with both programs valid on every design instance | 52 | 6 | 16 |
| 45 valid pairs with a design gap of at least 2 points | 43 | 2 | 0 |

For those last 45 pairs, both programs came from exactly the same skill. The difference between their implementations was large enough to repeat on the new instances in most cases. Looking at just one retained program hides this difference. Scores identify candidate programs to contrast. They do not identify which particular line or decision caused a gain.

A separate check compared *different texts*. It used 32 pairs of texts within the same previously frozen set and seed. For each problem we selected a text based on one or two independent searches on the design panel, then compared its output on a third independent search using selection instances. All three choices of third search were rotated. Relative to choosing a text by coin flip, using one prior search gained 0.18 score points; using two averaged prior searches lost 0.12. Here two prior searches did not consistently identify which text would give a better fresh program. These are dependent measurements on previously selected texts, not independent replications.

One future development trial would change the LS prompt. Show the same parent skill beside the better and worse program, their scores on the same design instances, and any exceptions. Ask the optimizer to identify one concrete action on which the programs would disagree, translate that comparison into a small text edit with a fallback, and leave the rest of the parent intact. Compare against ordinary LS on the same parent texts and matched new generations. The 43/45 result motivates using both traces as input; it does not show such edits improve skills. The two sequential drafts already collected for the primary trial are dependent, whereas the old program pairs in the table were independently generated. A trial using only the existing traces must check that its own paired gaps carry useful evidence.
