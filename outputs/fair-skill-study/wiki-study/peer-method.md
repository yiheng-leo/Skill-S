# Can the wiki learn which choices help the set?

This prospective second wiki arm joins the original CS/LS, full native SkillOpt and plain training wiki in the same paired evaluation described in protocol.md. The primary comparison remains plain wiki versus native SkillOpt. This arm additionally compares set-aware wiki evidence with the plain wiki. Test both memory arms on the same independent instances and sampling seeds, with the same replication condition for each. Report all results. No new test scores were available at specification.

## Evidence from the previous CS/LS training runs

We inspected each unique candidate in generations 1 through 10, whose observations would be available for a later proposal. Each observation is one skill on one problem, using the same 28 design instances throughout a run. For this diagnostic, both draft scores and the preceding set's best score must be valid on all 28 instances. Exclude initial skills and duplicate slots. A potential gain is the average of max(0, candidate score − best old score), treating the candidate as an additional option. The 0.5-point cutoff below is descriptive only.

| Historical seeds | CVRP gain ≥0.5 | Of these, H2 mean no better than H1 | Of these, both drafts together still gain ≥0.5 on the weaker-draft metric | Of those consistent cases, dropped by selection |
|---|---:|---:|---:|---:|
| 101–103 | 26 | 20 | 20 | 8 |
| 201–203 | 23 | 18 | 18 | 13 |

For instance, the discarded candidate s19 from seed 102, generation 6, had a weaker-draft gain of 2.10 points on CVRP. Conversely, on bin packing, only 1 of 17 cases in the first cohort and 3 of 8 in the second with higher H2 mean than H1 improved on the preceding set on any design instance. These are repeated observations from historical training, with both cohorts used for diagnosis. The new evaluation measures fresh deployments.

## Specification

Every round compares a candidate to the same three parents frozen at the start of that round. The initial set has no predecessor and receives the exact plain wiki prompt. For every later candidate the compiler sees additional evidence per group, including for discarded skills. On each design instance i, let b be the highest score among the three parents' retained programs, h1 and h2 the candidate's two sequential draft scores, and h the candidate's inner-selected draft score. Exclude a case with invalid b, h1 or h2 from these extra summaries and show the excluded count. The existing evaluator still scores invalid trials at −100.

* Record the mean of h − b, the number of strict wins, and the average of max(0, h − b).
* Record the count of cases where both drafts win and the average of max(0, min(h1, h2) − b). Zeroes enter both averages. These sequential drafts share context.
* Show one winning case, preferring the largest positive weaker-draft advantage, then the largest selected-draft advantage. When no program wins, omit the example.

The evidence measures potential extra coverage before removing any existing member. The full original selection rule decides which three survive. The additional information enters only the compiler's batch. The notebook size, compiler instructions, proposal instructions, two-draft evaluator, 36 opportunities and all calls remain matched to the plain wiki, apart from token counts and any duplicate proposals. No role receives another method's records. The deployment agent gets only the final skill text and common task instructions.

Training entry point is `python wiki_peer.py SEED`. The locked SHA-256 digests are `20737419aaa95baa3e8141b590548ea1842e059c205bcdfc14d954bc8f762d81` for wiki_peer.py and `d6176704bfd8e8050a0d43b96aaf469ac5d0eeee323c4aa2b3603d60bc82e0f9` for the shared wiki_train.py with optional hooks.
