# Does an improvement survive a fresh implementation?

We held the problems fixed and changed the code the agent wrote. Of the chains whose final skill beat its starter during training, **6 of 11 SkillOpt chains and 3 of 9 EvoSkill chains** still beat the starter on average when both texts were implemented again. This is a reason to verify an apparent gain before trusting it.

This is a retrospective check on six training seeds. The three chains per seed started from A, B and C. The methods used the same starters. Each reported score is a mean over 36 selection cases, 12 each for TSP, CVRP and online bin packing. The same 84 design cases guided both original and later two-draft searches. I verified the score files against hashes of the program and exact input cases. No test scores were read, no code was regenerated and no model calls were made.

## Why did training scores stay flat?

Each method had 18 chains with 11 opportunities to update after the starter. For each opportunity, compare the proposed skill to the leading skill **before** that step. These categories are mutually exclusive.

| Method | Used a cached result | Invalid proposal | Fresh, same 36 scores | Fresh, tied mean only | Fresh, worse | Fresh, better | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| SkillOpt | 5 | 0 | 77 | 0 | 101 | 15 | 198 |
| EvoSkill | 51 | 2 | 55 | 0 | 78 | 12 | 198 |

For 76 of the 77 SkillOpt matches and all 55 EvoSkill matches, the 84 design scores matched too. None of the matches had identical retained Python source across all three problems. Different code can produce the same scores. Neither unchanged scores nor a late plateau proves that another update would be useless.

SkillOpt accepted 15 edits. EvoSkill admitted 63 proposals to its pool of three possible parents. Only 12 increased the best score. An admission can help future exploration without changing the current best.

## Was the improvement repeatable?

Freeze the final skill and starter from each chain. Each had three archived searches with the same requested model seeds for each pair. Each search wrote two drafts per problem, chose a draft on the design cases, and scored that draft on the selection cases. Compare final minus starter within each pair, then average the three differences. Positive means the final skill won. Ties use a tolerance of one billionth of a point.

| Chains that improved during training | Count | Fresh wins / ties / losses | Won all three pairs | Mean training gain | Mean fresh gain | Median fresh gain |
|---|---:|---:|---:|---:|---:|---:|
| SkillOpt | 11 | 6 / 2 / 3 | 2 | +0.706 | -0.826 | +0.022 |
| EvoSkill | 9 | 3 / 1 / 5 | 1 | +0.934 | -2.302 | -0.376 |
| SkillOpt (no failed pair) | 10 | 6 / 2 / 2 | 2 | +0.755 | +0.296 | +0.046 |
| EvoSkill (no failed pair) | 8 | 3 / 1 / 4 | 1 | +0.770 | -0.104 | -0.188 |

The first two rows include all failures. An invalid program scores −100 per affected case. SkillOpt 703-A had one failed CVRP implementation. EvoSkill 802-B had two failed bin packing implementations. Each failed on all 12 cases of that problem. These failures strongly affect the mean. The last two rows are a sensitivity check excluding those entire chains. Never silently remove them.

A concrete example with no invalid programs is SkillOpt 702-B. Two edits passed the gate. The final text beat its starter by 1.657 points during training. Here is the same comparison with three fresh implementations.

| Search | Starter B | Final skill | Difference |
|---|---:|---:|---:|
| Original | 6.238 | 7.895 | +1.657 |
| Fresh 1 | 7.391 | 6.238 | -1.153 |
| Fresh 2 | 6.238 | 7.341 | +1.103 |
| Fresh 3 | 7.391 | 6.497 | -0.894 |
| Fresh mean | 7.007 | 6.692 | -0.315 |

## What to change in the next pilot

Keep each method’s normal acceptance rule and freeze all final skill texts first. Set aside an equal verification budget for every method. Reimplement the starters and finalists with matched fresh seeds on the same cases. Log differences and invalid programs. Keep these results separate from the search so they cannot affect acceptance. For a direct estimate of per-edit reliability, preselect which proposed edits and their previous leaders will receive the same independent check, including rejected proposals.

These records only verify endpoints. Multiple updates can separate a starter and its finalist. We cannot label individual decisions as mistakes or estimate their false acceptance rate. Conditioning on a positive training gain can inflate the original difference. Failures, imperfect seed control and three noisy repeats also matter. Each method uses shared cases and six seed blocks. The 18 chains are correlated, and this analysis cannot rank the methods or establish convergence.

Run `python3 -B gate_audit.py` in this directory to reproduce the check. The JSON includes all chains, including ties and unchanged texts, per-step scores, per-problem changes and all three paired redraws.
