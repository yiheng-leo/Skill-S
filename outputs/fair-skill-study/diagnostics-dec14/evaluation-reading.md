# How to check whether Skill-S really improved

**The main risk is that the skill which looked strongest during selection got lucky.** Four papers suggest ways to check. The proposed experiments below are our adaptations. None of these papers establishes that two drafts or five generations are sufficient.

### How consistent is the agent?

[τ-bench, ICLR 2025, Figure 4](https://proceedings.iclr.cc/paper_files/paper/2025/file/1b126cc38b8638e07bef37e7b2bb72bf-Paper-Conference.pdf) repeats the same task and distinguishes succeeding at least once from succeeding every time. The agent can look strong by the first measure and unreliable by the second.

**For Skill-S**, freeze a skill and repeat the whole inner search from scratch. Report its mean score, spread across searches and failure rate. At equal draft cost, compare one 20-draft search with ten two-draft searches. Use the same design cases to pick one heuristic from either strategy. Score that choice on separate cases.

### Where does the noise enter?

[Bouthillier et al., MLSys 2021, Figure 1](https://proceedings.mlsys.org/paper_files/paper/2021/file/0184b0cd3cfb185989f858a1d9f5c1eb-Paper.pdf) varied one source of randomness at a time and also repeated runs with all seeds fixed.

**For Skill-S**, first replay identical code on identical cases. Next regenerate code from the same skill. Then repeat full training and separately vary the instance split. Compare methods on matched seeds. Forty maps solved by one program provide only one independent observation of code generation.

### Is the baseline getting enough search?

[ReEvo, NeurIPS 2024, Figure 4 and §7](https://proceedings.neurips.cc/paper_files/paper/2024/file/4ced59d480e07d290b6f29fc8798f195-Paper-Conference.pdf) compared evolution curves against EoH and limited search to 100 heuristic evaluations. The authors explicitly caution that rankings may change at larger budgets.

**For Skill-S**, plot score against cumulative skill evaluations at 36 and 72 opportunities, then against actual tokens. Report cache hits separately. Compare an uninterrupted baseline run and three shorter independent runs, each protocol sharing the same total cap. Match the number of heuristic drafts at test time too.

### Will the winning skill still win tomorrow?

[Cawley and Talbot, JMLR 2010, Figure 2 and Table 8](https://www.jmlr.org/papers/volume11/cawley10a/cawley10a.pdf) show how selection can keep improving a validation score even as true performance worsens.

**For Skill-S**, select each set on development data, freeze it, and generate fresh programs for an untouched panel. For a diagnostic, use two draws to choose the winning skill per instance and a third to score it. This checks repeatability on that instance. Blind selection separately tests whether the agent can make the choice before seeing any outcomes.
