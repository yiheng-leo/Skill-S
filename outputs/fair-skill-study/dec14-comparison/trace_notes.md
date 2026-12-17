# Trace2Skill +Combined for heuristic design

This adapter tests the training method on the Skill-S mixed problem set.
Use the label **Trace2Skill +Combined, adapted**. Three independent chains
start from the three common documents. A chain never sees the other two
documents or any test scores. A separate runner handles the six seeds,
model, resource limits, and final test.

## Method and upstream material

[Ni et al., Trace2Skill, v5](https://arxiv.org/abs/2603.25158v5) describes
the three stages in Sections 2.2–2.4. Appendix A specifies a merge batch of
32. Appendix I illustrates prompt templates. The
[official reproduction guide](https://github.com/Qwen-Applications/Trace2Skill/blob/3d0b52a140f002a512930252b613c49048f7d5ac/README.md)
uses three evolution seeds and training validation to choose one skill.

The upstream README identifies the project as Apache 2.0. The adapter reads
eight templates at that revision as data. It verifies their SHA-256 digests
after newline normalization. The analyst role and workflow sections come from
the success and error log analysts under `analysis/`. The map, mixed-evidence
strategies, mixed merge prompt and headers come from `skill_evolver/prompts/`.
The adapter changes the application domain, compresses the analyst schema,
and restricts edits to one section. It uses local JSON parsing and a
single-document editor. It does not run the spreadsheet CLI, import third-party
Python, or ship any released spreadsheet skill.

## One chain

1. **Freeze the starter.** The shared evaluator runs nine independently
   seeded searches on the unchanged starter, including the common first
   evaluation. Each evaluation covers TSP, CVRP and online bin packing.
   Each family search writes two sequential Python drafts. There are 27
   family trajectories and 54 drafts in this stage. The 28 design cases per
   family stay fixed. Repeated searches do not create fresh instances.
2. **Label one family trajectory.** Use the evaluator's retained draft.
   If it is valid on all 28 design cases and matches or beats the reference
   on average, send it to the success analyst. Otherwise send it to the
   error analyst. The score is 100 × (reference cost / candidate cost − 1),
   with −100 for a failure. This threshold adapts the paper's binary labels
   to optimization. Matching the reference counts as success.
3. **Propose independent patches.** Each analyst sees the starter, interface,
   two programs, error feedback, design scores and retained draft for just one
   trajectory. The controller checks the cited line and the sign of the
   cited case score. For a failure, the patch writer also receives the
   requested input, retained code and other draft's score on that case.
   It can reject a diagnosis. This limited read-only check replaces the
   spreadsheet file tools and open-ended ReAct loop. It cannot establish
   that a proposed fix would have worked. All patches target the same
   original document. Scheduling is resource-limited and order does not
   feed earlier lessons to later analysts.
4. **Consolidate the whole pool.** Each of three independent merge calls
   receives every accepted patch. At most 27 patches fit the paper's
   32-patch batch, so one reduction level suffices. Each response proposes
   an append or an exact, unique replacement in the single guidance section
   of SKILL.md. No patch subsets are scored. The program validates the edit,
   the cited trace IDs and the 9,000-character limit. The edited body is the
   deployed skill. The three candidates share a single frozen patch pool.
   This repeats the merge stage rather than replaying the full paper pipeline
   under three evolution seeds.
5. **Validate.** Freeze the three proposals before evaluating any of them.
   Score each once on the shared evaluator. Use mean score on the 36
   selection cases to choose the best candidate if it strictly exceeds the
   starter's mean over its nine rollouts. Otherwise return the starter.
   Ties among winning proposals go to the earlier one. This selection has
   unequal estimation noise for starter and proposals. It has no access to
   test scores. Selection outcomes never appear in proposal prompts.

Each chain uses 9 + 3 = 12 evaluation opportunities, giving 36 per seed.
An opportunity includes six inner calls, assuming all drafts are fresh.
Actual paid calls may differ because the first rollout can come from cache.
Track operator calls and tokens separately from evaluation opportunities.
The paper uses a different task, model and budget.

## Audit and failure behavior

`trace-history` stores rollout tags, labels, selected drafts, accepted
evidence and patches, accepted counts by role, proposals, reported support,
validation scores and the selected index. Index zero means the starter.
Trace IDs identify the roll and family. Reported support records the
model's attribution and does not prove each trace contributed causally.

The controller allows one correction per invalid analyst or map response
within an 18-call shared correction budget, plus one correction for each
invalid merge. Explicit skips need no repair. Invalid records are excluded.
An invalid merge consumes its validation slot with an ineligible identity
candidate. Empty pools and chains with no valid merge retain the starter
and are marked separately. The upper bound is 27 analysts + 27 patch calls
+ 18 corrections + 3 merges + 3 corrections = 78 operator calls.
Transport errors propagate for the runner to handle.
