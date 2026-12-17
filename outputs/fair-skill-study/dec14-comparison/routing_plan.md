# Pre-decision routing follow-up

The initial direct LLM test, before either added baseline was scored, often returned the first displayed choice. Test a second, no-extra-call policy, with all members anonymized by position and no scoring on test before selection. The 120 test cases are a reused comparison panel. This is an exploratory diagnosis, not independent confirmation.

Freeze the policies below before computing their results. Use only the already available training records for each selected text, no labels for new test instances. Use records for retained IDs in Skill-S and the final program in SkillOpt. Average available training records of an identical final text in a given chain (Trace2Skill can have multiple starter rolls); skip unused slots.

1. For each problem pick one fixed skill using the 12 selection cases. This is a practical baseline that has no test data.
2. For the same problem, use k-nearest neighbors with k=5 among 28 design and 12 selection instances equally. Standardize features on the training instances only. Choose the skill with largest average score on those neighbors. Ties resolved by the per-family selection mean and then earlier slot. The cost-sensitive goal is score rather than frequency of winning. Use size, geometry, capacity and demand, without generator categories or numeric IDs. Online bin packing sees only the first arrival and bin capacity.
3. Check whether to rely on neighbors per family. Fit k=5 on design only; for each of the 12 selection cases compare its chosen member's mean score with using the same fixed skill selected from design. Use neighbors if the paired advantage exceeds one estimated standard error; otherwise use the family policy. This is a heuristic switch, not a significance test. No parameter tuning on test. 

Report original raw model, random, all three policies and hindsight separately. Research background: [SATzilla2012](https://ml.informatik.uni-freiburg.de/wp-content/uploads/papers/12-SATzilla-solver-description.pdf) emphasizes the cost of a wrong choice. [SkillRouter](https://arxiv.org/abs/2603.22455) studies retrieving relevant skills from very large registries. Here all three skills are already relevant to the same task, and we must identify which one will actually perform best.

