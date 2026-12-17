# Recheck the Skill-S test scores

This compact archive has the numbers used in the main comparisons. It can be opened on a computer without the original training project or model credentials. Unzip the files into one directory. Run `python3 check_scores.py` from there. Python 3.9 or later is sufficient. The verifier checks file integrity and independently recalculates all per-seed Set, Fixed, Gain, held-out draw scores, family-choice scores and failure totals. It does not call an API, run generated code or repeat training.

## Read one example by hand

In assignments.csv, filter by stage abc, budget 36, seed 91503, method set, problem cvrp. The nine rows correspond to three slots and three implementations each. Match the id in each row to implementations.csv. The column test_10 refers to the tenth CVRP case in abc-instances.json. Average the three values for each slot. The best of those three averages is the Set contribution of that case. Repeat on test_26. Slot indices count positions inside a set. They are separate from proposal identifiers.

Implementation rows contain 12 validation scores and 40 test scores. A draw uses two drafts on 28 design cases, selecting one program before it sees the validation and test scores. Scores are 100 times (reference cost divided by achieved cost minus 1). Higher is better. Invalid results score −100. A failed_programs entry counts a program once if any test case fails. Failures count every failed test case. Hashes identify text and selected code without including their contents. A slot may reuse an identical record in another comparison.

## Definitions

- Set averages the best slot mean on each case after averaging three implementations.
- Fixed allows one slot per problem, chosen after seeing its test average. Gain equals Set minus Fixed. It is always nonnegative up to rounding.
- Held uses the other two implementations to choose a slot for a case or family and scores the choice using the third. Rotate the held implementation three ways and average. Ties share weight equally. This uses two scores on the same test input.
- Blind here picks one slot per family using its validation average across newly written programs. The later pre-write selection checks use only training implementations and are separate.
- Each problem contributes equally. The independent unit for uncertainty in the reports is a training seed. The 120 instances are shared within an experiment. Budget is the cap per training seed. Curves show the current retained set. Different horizons can be different trainings. Costs charge caches shared across arms to each arm for comparability. Do not add cost rows to estimate physical API usage.

## Keys

In abc, set denotes Skill-S, opt denotes three SkillOpt chains, start repeats S0, wide retains additional parents and random uses independent proposals. Same repeats the individually strongest retained text. For the same archive, match selects a complementary trio, top ranks candidates individually and raw uses plain selection means. Actual matches the largest even prefix that fits SkillOpt's realized training evaluations. In any follow-up results, dev is the small screening comparison and confirm uses fresh seeds and instances. Rewrite, Prior and Transfer are different ways to propose a complete skill. Informed is SkillOpt with added task context. Postopt reselects three from its training archive. These names are lower case in CSV files.

The archive contains numerical results and a verifier. It omits raw provider receipts, conversations, generated program source, credentials and the original private repository. Recomputing the scores checks the arithmetic and the reported selections. It cannot certify that a hosted model would generate the same code again.

