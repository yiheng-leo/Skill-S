# A second comparison using a training-token limit

The main budget in A/B/C is an evaluation opportunity. We saw that the common cap on input plus output tokens led to different conclusions at different checkpoints with saved programs. We predefine this extra check before asking for fresh implementations on a separate panel. It cannot replace the primary comparison. It uses the same trained texts and seeds, so it cannot count as independent training replication.

Take the six seeds and the 144-opportunity trajectories from A/B/C. Use the entire interval of training token caps for which every method and seed has at least one and at most its final six-opportunity checkpoint. Its endpoints are 184,235 and 797,757 tokens. These are determined solely by the recorded costs and checkpoint spacing. They are a common observed range, not proposed optimal budgets.

## Schedules

The Skill-S export is its current set at the last complete generation under each cap. SkillOpt uses the outputs of all three chains from the same horizon. Charge the cumulative metered optimizer, heuristic-writing and validation-generation tokens, including rejected proposals. Caching has the same accounting as the primary study. The optimizer's native editing logic never changes. Both methods start from S0. Compare the following under the same cap.

1. **Primary here.** Skill-S vs the 16-epoch SkillOpt schedule. To reduce the penalty from coarser token use, stop SkillOpt after any common completed step in its three chains. That yields checkpoints every three opportunities, twice as often as the A/B/C charts. Compare synchronized steps, never cherry-pick a favorite chain.
2. **Spacing sensitivity.** Require six opportunities in each checkpoint of both algorithms, exactly as in A/B/C.
3. **Horizon sensitivity.** Compare to the original four-epoch SkillOpt schedule using the more frequent checkpoints. Same unaltered earlier training. This does not optimize the original algorithm for tokens.
4. **Extra allowance for SkillOpt.** Score the first three-opportunity checkpoint reaching or exceeding each cap. This can give SkillOpt extra tokens. It tests how sensitive the comparison is to a method stopping between checkpoints. It is not a matched-cost result.

No scores are used to construct these policies. Comparisons are post-hoc truncations of trajectories trained for an evaluation cap. They do not model predicting future request lengths or cancelling a partly completed edit. Total cost combines input and output tokens with equal weights and does not imply the same price or run time.

## Fresh evaluation and summary

Use new implementation seeds and the original programming prompt. Generate three independent two-draft implementations per slot and problem and use the same fixed training/validation cases. Evaluate on a new shared 120-case panel. Charge each export for 54 coding calls. Store identical texts using the same implementation seeds in a cache. Repeated copies inside a set have separate seeds. The training cap excludes readout costs. Include readout costs separately.

Use every actual change in the union of checkpoint costs across methods and seeds to integrate each score exactly. Our main statistic is the mean Set difference under a uniform distribution on the log of the common token limit. This weights proportional budget increments equally. Report Fixed, Gain, held-out implementation Gain, consumption, family differences and test costs too. For sensitivity show the mean across a uniformly drawn token cap and both endpoints. The paired unit remains the training seed. Interpolation never creates new training results or new independent trials.

Both the design of this check and interest in the upper endpoint were prompted by looking at the saved-program comparison. It is an exploratory robustness study. For why we measure the cost axis separately see [GraphSkillEvo, Fig. 3](https://arxiv.org/pdf/2609.21749#page=7).

