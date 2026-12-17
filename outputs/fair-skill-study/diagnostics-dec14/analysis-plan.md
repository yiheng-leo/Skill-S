# Additional checks before the full trajectories finish

I inspected draft 2 and a few draft 5 entries before adding these secondary analyses. They are exploratory. No new model calls needed for this replay.

### Same draft budget, different use

Borrow the idea of allocating a fixed budget across restarts and revisions from [Snell et al., ICLR 2025, §6.2](https://openreview.net/pdf/c6b1928c3af73839a4844529a49346b199cffc28.pdf#page=8). The question here concerns heuristic design, not their math tasks.

* At ten calls per problem and skill, compare one chain of ten drafts, two independent chains of five and five independent two-draft chains.
* At twenty calls, compare one chain of twenty, two chains of ten and four chains of five.
* Each configuration selects one program using design validity, design score, earliest draft within a chain and first chain for exact ties. For a given number of chains average over every subset of the five seed IDs. Tied scores across chains receive equal weight in the replay, equivalent to randomizing chain order before allowing the first winner. The selected program's 12 selection scores remain hidden until after the choice. Aggregate over the same six texts and three problem families. No winning subset selection. Overlapping subsets are not independent replicates.
* This measures the ability to produce ONE usable program on an equal draft budget. It does not replace averaging multiple independent implementations to estimate skill fitness. Token usage can differ.
* Report the difference between a failing policy becoming executable and an already executable policy improving. Record first valid draft on each trajectory. Keep failures in primary numbers. Compare seed-level 2→20 differences, plus the subset where both are valid as a sensitivity analysis only.

### Control checks

The same program executed again should receive the same score. Repeat the actual isolated evaluator for a fixed sample, bypassing the program cache. Compare against stored design and selection scores. Include reference and intentionally poor valid rules as positive controls to check evaluator responsiveness. This is separate from designing fresh code.

[ReEvo, NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/file/4ced59d480e07d290b6f29fc8798f195-Paper-Conference.pdf) motivates reporting budget curves. [Agarwal et al., NeurIPS 2021](https://proceedings.neurips.cc/paper_files/paper/2021/hash/f514cec81cb148559cf475e7426eed5e-Abstract.html) motivates reporting variation and individual seed outcomes. Avoid treating 120 shared cases as 120 training seeds. No new superiority claims from small samples.
