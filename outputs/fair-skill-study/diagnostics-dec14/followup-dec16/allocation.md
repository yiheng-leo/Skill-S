# How to spend 36 evaluation opportunities

This is a separate diagnostic of the budget allocation. It is motivated by a large difference in the number of texts evaluated and by the same-text uncertainty analysis, which already inspected the A/B/C logs. The question follows [Wang and Lu, ICML 2026](https://proceedings.mlr.press/v306/wang26ff.html). This study does not implement their optimizer.

The source is the first 36 proposal attempts per seed of the independent-proposal control. In that control, no outcomes or parent edits from the search enter any later writing prompt. Verify this in the request receipts. Use only the proposal text, its ordinal and the allocated raw implementation scores. Ignore the original ranking, parents and survivors. The first text is S0 and a failed edit may yield S0 again. Keep each attempt charged. For selection, only the earliest occurrence of any distinct text is eligible. In the first 18 proposals of each seed there are 9 to 14 different texts. Among the first 30 there are 14 to 22. These counts were checked before freezing the design. No downstream scores on the new panel have been requested.

Within each seed, the experiment compares the following policies. Each implementation opportunity still covers three problems with two drafts per problem.

- Narrow uses the first 18 proposals, one implementation each. This is an 18-opportunity lower budget.
- Breadth uses 36 proposals, one implementation each.
- Repeat uses the first 18 proposals, two implementations each.
- Screen uses 30 proposals, one implementation each. It then keeps six candidates and checks each of those once more. The six are chosen greedily, always preferring fewer design failures and then maximizing the coverage of the current subset, using the visible first scores only.
- Full uses all 36 proposals twice. This is a 72-opportunity upper budget.

The three central policies have 36 implementation opportunities each. The first and last allow a comparison at fixed proposal count. The training tokens and number of proposal-writing calls differ, and are reported separately. All methods use the same final rule over the eligible trios. Prefer fewer candidates with a failed design case, then maximize the same two-implementation complementary merit as the original Skill-S pooled control. With one implementation this reduces to the average per-case best, weighting design and selection equally. Resolve exact ties by the average of individual scores on the available design and selection cases, then by earliest proposal indices. This is a retrospective allocation experiment over a common stream of independent proposals. No evolutionary algorithm is allowed to use a hidden second implementation to choose later prompts.

Before asking for code for any of the five portfolios, fix all choices locally. Test on a new shared panel with 40 cases per family and no overlap with preceding panels. Use the original A/B/C task wording, three fresh two-draft implementations of each text, and exactly matched implementation draws within a seed. The primary contrast is Breadth minus Repeat on fresh Set. Report paired differences, Fixed, Gain and held-out-draw Gain for all five. Use the second-look screening policy as a challenge rather than choosing which comparison to publish after seeing the results. All six seeds are reused. Results describe these proposal streams, not a new replication of the primary Skill-S vs SkillOpt comparison. The selected training and blind policies from the separate follow-up remain unchanged.

