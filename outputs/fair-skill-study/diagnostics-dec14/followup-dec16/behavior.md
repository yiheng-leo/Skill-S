# Do distinct skills actually lead to different decisions?

Even three copies of an identical instruction can produce three different programs. An apparent benefit from choosing the best program on a map could just be random variation in how the agent implements a skill. Here we test a narrower mechanism. If a text preserves a useful rule, different implementations of that text might agree with one another more often than with implementations of a different text.

## What each program sees

Freeze all previously selected source programs. Never request new code. For the 40 cases of each family, follow the reference policy from start to finish. Immediately before each reference action, ask every program what it would do at that same state. Advance with the reference choice regardless of any program's answer. This prevents choices made early in one program from changing the inputs given to the others. The real unmodified project objective supplies the states. Programs execute only in the original isolated worker. Independently check the legal actions on the host.

Only include decisions with at least two legal alternatives. For CVRP returning to the depot counts as an option away from the depot. Count two bins with identical free capacity as the same action. Compare node IDs on routing and the chosen capacity on online bin packing. Never expose future items to the scoring function. Weight all eligible steps equally within a family and seed. These states occur under nearest feasible or Best Fit. They need not represent what a trained policy would encounter following its own choices.

## Compare nine programs per case

Each row has three slots with three test implementations in each. Compare choices in the nine pairs of implementations of the same slot and in the 18 pairs from different slots with different within-slot draw indices. We omit matched indices because distinct documents can have the same requested generation seed for a given draw. In a repeated-text control, each of the nine programs has its own request index. The difference is the disagreement rate across slots minus that within a slot. A positive difference means decisions vary more when the slot changes. It says nothing about which decision is better.

Report a complete-case contrast for states where all nine programs ran successfully, with the number of usable decisions. A faulty action or crash makes the entire program unavailable on that case. Also show worst-case limits over all reference states, allowing each missing pair to agree or disagree. Bounds are deliberately conservative and do not assume independent failures. Aggregate by seed first. Never count decisions as independent replications. Use all six seeds for each family. Keep repeated copies of S0 and the training-selected single skill as controls.

Use budget 36 on the original A/B/C panel for development and budget 36 on the new confirmation panel for the prospective comparison. Do not use these results to select a pilot arm or alter a training run. All data are imported from frozen readouts. This is a mechanism check, separate from the primary performance comparison. It is not a test of causal effects on solution quality.
