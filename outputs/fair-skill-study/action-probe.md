# What do the generated heuristics actually choose?

On four old design instances per problem, we replayed the same sequence of decision states for all programs. The maps are the first two instances in each of the two problem-specific groups from the December 11 design split, chosen in stored order before probing. Each pair therefore contains one example at each available size. We used the three selected skill implementations from each of three training seeds (42–44), for both Skill-S and the native fast+slow SkillOpt 21-slot comparison. These are the programs retained after the old two-draft inner search. There are no test scores, new code generations, paid model calls or data from the live experiment.

**Result.** Exact immediate-cost ties are absent on these states. Nevertheless Skill-S often makes a different choice from reference, especially in CVRP. The value of a different move varies substantially by problem. In bin packing, changing just that decision yielded fewer bins only 3 times in 266 deviations.

| Problem | Eligible states | Within 0.0001% | Within 1% | Within 5% |
|---|---:|---:|---:|---:|
| tsp | 104 | 0 | 0 | 13 |
| cvrp | 81 | 0 | 4 | 14 |
| bp | 113 | 0 | 0 | 9 |

The relative gap is (second lowest cost − lowest cost) / lowest cost. For TSP and CVRP it compares distances to the two nearest feasible customers. CVRP programs may also return early to the depot. For bin packing we compare the two smallest *distinct* available bin spaces, the ranking key in the reference best-fit code. Choosing between bins of identical remaining space counts as the same decision. States with fewer than two comparable alternatives are omitted: 4/108 TSP decisions, 7/88 CVRP decisions, and 95/208 bin-packing decisions. These are different within-problem ranking measures.

| Method | Problem | Program agrees with reference | Two skills agree with each other¹ | Forced alternative helps / hurts / ties |
|---|---|---:|---:|---:|
| Skill-S | tsp | 767/936 (82%) | 648/936 (69%) | 113 / 56 / 0 |
| Skill-S | cvrp | 447/729 (61%) | 340/729 (47%) | 119 / 156 / 7 |
| Skill-S | bp | 751/1017 (74%) | 603/1017 (59%) | 3 / 18 / 245 |
| SkillOpt | tsp | 776/936 (83%) | 661/936 (71%) | 140 / 20 / 0 |
| SkillOpt | cvrp | 501/729 (69%) | 357/729 (49%) | 119 / 98 / 11 |
| SkillOpt | bp | 1017/1017 (100%) | 1017/1017 (100%) | 0 / 0 / 0 |

¹ All three unordered pairs per selected set, averaged over available state observations. None of the submitted decisions on the eligible reference states were invalid. This observation applies to these already-selected implementations on this specific reference path. It does not describe invalid code among training candidates or behavior after a program follows its own path. Repeated observations across programs, steps and seeds share the same maps, so counts should not be treated as independent trials.

For each alternative, we replayed the reference up to that step, forced the recorded alternative, then finished all remaining decisions with the same reference rule. The outcome is shorter/longer/equal route length for routing and fewer/more/equal final bins for packing. For online packing the program saw only the current item and candidate spaces; we used the rest of the stream only to score the completed counterfactual. A move that works only through subsequent coordinated decisions can look different under this local diagnostic.

**Training implication.** More disagreement alone would reward many packing moves with no benefit. A concrete experimental edit would give LS a pair of similar training states where the same change respectively helped and hurt the final objective, and ask for a conditional decision rule. CS could prioritize an instance where a teammate fails and a different action actually lowers cost. We have measured these contrasts; their effect on a newly trained skill set requires a separate development trial.

**Per-program intervention counts.** Entries are helped / hurt / tied for deviations from reference.

| Method | Seed | Skill slot | TSP | CVRP | Bin packing |
|---|---:|---:|---:|---:|---:|
| Skill-S | 42 | 1 | 58 / 0 / 0 | 5 / 17 / 0 | 0 / 0 / 10 |
| Skill-S | 42 | 2 | 14 / 27 / 0 | 10 / 14 / 3 | 0 / 3 / 32 |
| Skill-S | 42 | 3 | 0 / 0 / 0 | 17 / 25 / 0 | 0 / 0 / 0 |
| Skill-S | 43 | 1 | 1 / 3 / 0 | 22 / 27 / 0 | 0 / 0 / 0 |
| Skill-S | 43 | 2 | 23 / 3 / 0 | 3 / 9 / 0 | 1 / 5 / 39 |
| Skill-S | 43 | 3 | 7 / 11 / 0 | 22 / 28 / 3 | 1 / 4 / 72 |
| Skill-S | 44 | 1 | 7 / 3 / 0 | 9 / 4 / 0 | 0 / 1 / 9 |
| Skill-S | 44 | 2 | 0 / 0 / 0 | 25 / 26 / 1 | 1 / 4 / 70 |
| Skill-S | 44 | 3 | 3 / 9 / 0 | 6 / 6 / 0 | 0 / 1 / 13 |
| SkillOpt | 42 | 1 | 58 / 0 / 0 | 38 / 16 / 2 | 0 / 0 / 0 |
| SkillOpt | 42 | 2 | 4 / 0 / 0 | 4 / 2 / 0 | 0 / 0 / 0 |
| SkillOpt | 42 | 3 | 0 / 0 / 0 | 8 / 9 / 3 | 0 / 0 / 0 |
| SkillOpt | 43 | 1 | 7 / 3 / 0 | 15 / 9 / 0 | 0 / 0 / 0 |
| SkillOpt | 43 | 2 | 8 / 16 / 0 | 9 / 8 / 0 | 0 / 0 / 0 |
| SkillOpt | 43 | 3 | 58 / 0 / 0 | 23 / 38 / 3 | 0 / 0 / 0 |
| SkillOpt | 44 | 1 | 2 / 1 / 0 | 15 / 13 / 3 | 0 / 0 / 0 |
| SkillOpt | 44 | 2 | 3 / 0 / 0 | 2 / 2 / 0 | 0 / 0 / 0 |
| SkillOpt | 44 | 3 | 0 / 0 / 0 | 5 / 1 / 0 | 0 / 0 / 0 |

Frozen Skill-S programs: `../convergence-study/frozen.json`. Native SkillOpt programs: `../convergence-study/opt-full/seed-{42,43,44}/frozen.json`, 21-slot portfolios. Design split: `../convergence-study/instances.json` (only the design key used). Script and raw reference-choice counts, per-member valid action IDs and case IDs are in [action_probe.py](action_probe.py) and [action-probe.json](action-probe.json).
