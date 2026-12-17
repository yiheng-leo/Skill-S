# First-generation selection pilot

This study is separate from the four-method training. It uses no final test cases. It asks whether selection criteria alone work when given precisely the same candidates.

Freeze the first six candidates (the three starters and the three proposals in round one of the full Skill-S method). Use the first generation so later proposals cannot be a consequence of selection among these six. The starters and first proposals depend on existing development experience. The data cannot give a fully independent test.

For each candidate use one search on the 84 design cases. Hide the other search on all 36 selection cases until after choosing three candidates. Reverse search roles and average the two directions within each seed. The 12 directions are not independent replications. Scores include all failed programs. All rules first minimize the number of members with any invalid result on the visible design cases. For remaining ties choose earlier indices. The proposed set selection rules are deliberately simple.

- Keep the three highest individual mean scores.
- Optimize the set score by choosing the triple whose per-case winner is best on average.
- Optimize the average result of the three two-skill subsets. This asks for backup if any member fails to provide a good program. Compare the same set of three on the other search.
- Optimize the mean coverage of the weakest fifth of cases (17 of 84). Break ties by the full mean. This asks whether deliberately encouraging weak-case coverage improves performance on new cases.
- Control with the original three starting texts.

Report held-out average, complementary gain over the hindsight best per problem, and weakest fifth. This tests the ranking principle with one visible search. The full Skill-S uses a more involved rule with two searches and both splits. This follow-up does not estimate the effect of changing the entire training loop.
