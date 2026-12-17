# How much difference remains within one kind of instance?

This is a secondary numerical check using saved results. A/B/C results were already known. The analysis was designed before selecting a modification on the development panel and before confirmation training. It cannot change the winner or the main comparison. The comparisons reuse all available outputs and never call a model.

First allow one of three slots to be chosen separately for each of the 12 groups. A group fixes the problem, its size and its distribution. For example, small uniform TSP has ten cases. Choose the slot with the best average over those ten cases, then use that slot on all ten. Calling this Grouped, the average per-instance improvement can be written as

    Set - Fixed = (Grouped - Fixed) + (Set - Grouped)

The second term asks how much benefit is still possible within a known group. It is an upper estimate from observing outcomes. Even identical texts can show apparent benefit. For a repeatability check, average two implementation draws per slot, pick using those two and score the third. Rotate which draw is scored. In a tie use the mean of the tied slots. The third draw can make a gain negative. Knowledge of the full item distribution cannot be assumed in an online deployment. All three levels are descriptive.

Compare Skill-S to SkillOpt on A/B/C at 36, 72 and 144, then compare the chosen modification to informed SkillOpt at 36. Include all paired seeds. Report the realized difference and the range after omitting any one seed, keeping matched seeds together. For the three primary score summaries use the same crossed resampling as A/B/C. Run 10,000 draws with seed 11566 plus the opportunity budget. Each draw samples six seed pairs with replacement. Independently sample ten cases with replacement within each of the 12 groups. Reuse each sampled case list for every seed and both methods. Recompute the family winner in each draw. The 2.5 and 97.5 percentiles describe sensitivity to these particular seeds and cases, without reproducing training or a different distribution of tasks.

Finally use a sensitivity analysis for program failures. Retain the original penalty of −100 as primary. Replace it with −25 in a separate diagnostic on exactly the same generated results. This change cannot alter what was trained. It can change which slot wins the comparison. Zero means reference performance, and a crashed program never receives that score.
