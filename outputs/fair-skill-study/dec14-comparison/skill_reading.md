# What does a complementary skill set buy us?

**Research notes, 14 December 2026.** Two offline checks on the existing six seeds and 120 shared test instances. These analyses were chosen after the main results were known. They add no independent test cases and required no model calls. We retained the existing model outputs, programs and scores.

## 1. Would three tries with one skill work just as well?

Imagine we have enough budget to generate three TSP programs. We could ask A three times. Or we could ask A, B and C once each. In either case, run the three programs on the same map and take the shortest valid route. This tests whether *changing the skill* adds anything beyond giving the agent another try.

| Method | Repeat the skill chosen on training cases | Repeat the best skill per problem in hindsight | Use one program per skill | Mixed minus hindsight repeat | Positive seeds |
|---|---:|---:|---:|---:|---:|
| Initial A/B/C | — | 9.061 | 9.431 | +0.370 | 6/6 |
| SkillOpt | 9.070 | 9.308 | 9.432 | +0.124 | 5/6 |
| Skill-S Full | 9.053 | 9.058 | 9.688 | **+0.630** | 6/6 |

All values are mean score points. The training choice uses the final texts’ recorded performance on the 12 selection cases per problem. The hindsight repeat control is deliberately generous. For every skill, take the best of its three programs on each instance and then average those 40 scores. Pick whichever skill has the largest average for that problem. We give the control this extra information to avoid blaming a poor selection rule for weak repeat performance.

For the mixed strategy, each skill has three archived programs. Form all 27 combinations with one program from A, one from B and one from C. We average the 27 best-of-three scores. Each decision has three options. We never pick the best combination from those 27. Restricting the calculation to matched draw indices gives 9.442, 9.432 and 9.688 in table order. The full calculation estimates the expected result of sampling independently from each skill’s three observed programs. All failures keep their original penalties. No program is retrained. This matches the number of candidate programs available at decision time. It does not equalize training tokens or measured runtime.

| Mixed minus hindsight repeat | TSP | CVRP | Online bin packing |
|---|---:|---:|---:|
| Initial A/B/C | +0.732 | +0.378 | 0.000 |
| SkillOpt | +0.091 | +0.280 | 0.000 |
| Skill-S Full | +0.913 | +0.978 | 0.000 |

**Interpretation.** Across the six runs, Skill-S gains over repeating one of its own skills on routing. A nontrivial gain is already present before training. Skill-S also has a higher mixed score than the initial set in all six runs, by +0.257 on average. Its mixed score exceeds SkillOpt's in five of six runs by +0.256 on average. Seed 803 accounts for much of that difference. Omitting it solely as a sensitivity check reduces the mean difference to +0.056. Keep all six in the headline comparison.

**Scope.** This is a separate metric from the main set score, which averages three programs per skill before choosing the winning skill. It is also separate from blind retrieval. For offline routing, the costs are available after generating three complete routes, so an application can choose the shortest. For online bin packing, an agent must commit before observing the stream. The best final packing is a hindsight diagnostic. Here all three methods matched Best Fit under best-of-three.

## 2. Do different code files actually behave differently?

We compare each retained program’s vector of 40 scores on one problem. A match requires every score to agree within 1e−9. Compare only within a training seed, with one set of three skills and three programs per skill. A seed offers nine pairs from the same skill and 27 pairs from different skills. Pairs share programs, so these are descriptive counts. They are not independent observations.

| Set | Problem | Same skill, matching profiles | Different skills, matching profiles | Incomplete programs excluded here |
|---|---|---:|---:|---:|
| Initial | TSP | 35/54 | 0/162 | 0 |
| SkillOpt | TSP | 28/54 | 10/162 | 0 |
| Skill-S | TSP | 40/51 | 15/150 | 2 |
| Initial | CVRP | 54/54 | 0/162 | 0 |
| SkillOpt | CVRP | 42/52 | 9/156 | 1 |
| Skill-S | CVRP | **54/54** | **0/162** | 0 |
| Initial | Bin packing | 46/54 | 54/162 | 0 |
| SkillOpt | Bin packing | 46/54 | 114/162 | 0 |
| Skill-S | Bin packing | 50/54 | 99/162 | 0 |

**CVRP is the cleanest illustration.** All 54 within-skill pairs in Skill-S agreed on the scores of all 40 maps, although only two pairs had identical code hashes. The three guidance documents led to distinct profiles in every run. The initial set showed the same pattern. Training improved the quality of the combined solutions, while these counts show no increase in CVRP profile diversity.

**Bin packing is a boundary case.** Many skills produce the same bin counts over all 40 streams. Even distinct profiles need not improve the set. One rule can be uniformly worse. A new skill should earn credit for measured improvements on the cases the current set handles poorly. Differences in prose, source hashes or output diversity alone cannot establish useful complementarity. Equal final costs also do not establish identical routes or decisions.

## 3. Eight papers with direct implications for the next study

Publication labels below use venue records where available. The two arXiv-only entries are research leads.

1. **Romera-Paredes et al., [FunSearch](https://doi.org/10.1038/s41586-023-06924-6), Nature 625, 2024, online 2023.** The [methods](https://storage.googleapis.com/deepmind-media/DeepMind.com/Blog/funsearch-making-new-discoveries-in-mathematical-sciences-using-large-language-models/Mathematical-discoveries-from-program-search-with-large-language-models.pdf#page=18) group programs by scores on each input. That inspired check 2. For training, flag likely duplicates using the two independent **design** profiles. A duplicate can still provide a useful repeat measurement. Count its evaluation cost and request a distinct decision rule in a later scheduled CS slot.

2. **Zhu et al., [DivSkill-SQL](https://arxiv.org/html/2605.21792v1), May 2026 preprint, §3.2.** Later skills target cases earlier ones failed to solve, with recovery guiding edits. This is close prior work on complementary skills. Our programs each solve many instances and can differ in continuous cost even when both solutions are feasible. Check 1 borrows the repeated-skill control. A useful CS extension would target large *persistent* quality gaps on design cases and record any loss of previously strong coverage.

3. **Wu et al., [RefineEvo](https://proceedings.mlr.press/v306/wu26ap.html), ICML 2026, [Table 5 and Appendix G](https://arxiv.org/html/2607.11358v1).** Their planner schedules and revises heuristic operators. Against applying all operators, it saved substantial tokens while quality differences varied by benchmark. A controlled pilot here would keep the same 15 proposal slots, replacing a scheduled LS with CS only after repeated profile duplication. Include an equally frequent random replacement arm and track the token cost of deciding when to switch.

4. **Ren, Kang and Zhang, [SkillAlign](https://aclanthology.org/2026.emnlp-main.2565/), EMNLP 2026.** They hold the candidate skill and agent fixed while changing how the skill appears to the agent. For the blind router, compare full instructions against a compact representation with the same fields for every skill. Rotate order, charge the extra tokens, and evaluate on new instances. An agent that sees shorter alternatives may be less sensitive to display order. That prediction still requires testing.

5. **Cho and Park, [Skill Following](https://aclanthology.org/2026.findings-emnlp.244/), Findings of EMNLP 2026, §3 and Table 2.** Their paired evaluation measures outcomes on the cases where retrieval actually happened. Adapt this principle when a router departs from a fixed skill per problem. On those exact instances, count wins and losses and add up points gained and lost. Report how often the router switches and its full-panel score alongside the conditional result. Our comparison uses continuous costs, so it differs from their binary metric.

6. **Xiong et al., [SkillPyramid](https://aclanthology.org/2026.emnlp-main.1177/), EMNLP 2026, §2.** Shared procedures become reusable components and broader patterns can be induced from individual skills. A small alternative to an extra knowledge layer is a single common feasibility rule plus one distinct decision rule for each member. Hold the total input length and set size fixed. Evaluate whether this reduces failures without increasing identical score profiles.

7. **Huang et al., [From Heuristic Selection to Automated Algorithm Design](https://arxiv.org/abs/2603.02792v3), 2026 preprint listed as under review.** Their black-box optimization study finds strong influence from prior strategy instructions and code examples. That is a reason to vary starter quality. Repeat the same comparison with equally weak generic starters for all methods, retaining the existing strong-start experiment. Report improvement over the matching start for each condition.

8. **Djire et al., [Quantifying Memorization Advantage in Code LLMs](https://doi.org/10.1145/3744916.3764554), ICSE 2026, pp. 27–39.** They probe sensitivity to changes in coding benchmarks. For these tasks, separate two tests. First, re-index non-depot nodes and reflect coordinates with the program frozen. Second, change task wording and argument names consistently and have the agent regenerate code. A change in the first test may reflect tie-breaking or representation dependence. A change in the second may reflect prompt sensitivity. Neither alone demonstrates training-data contamination.

## 4. What an ICML reviewer can still challenge

| Reviewer question | Strongest next test | What this study already supports |
|---|---|---|
| Why evolve skills when a fixed set of heuristics works? | Freeze initial texts, evolved texts and directly optimized code. Generate new code from both text conditions on a held-out variant or a second coding model under matched search costs. | The mixed result improves over the initial set on these six runs. Transfer to a new problem remains open. |
| Did complementary training matter, or did any three strong seeds suffice? | Hold proposal pools fixed and replay selection by individual mean versus set benefit on disjoint cases. Follow with end-to-end matched retraining, because the next generation depends on selected parents. | The initial set was already complementary. Repeating one final skill is a weaker control than testing the whole initial set. |
| Is the best-of-three result deployable? | Use shortlisting or fixed per-family selection before program generation. Give offline routing a separate all-three execution budget. For online bin packing commit before the stream. | The after-execution check supports a possible routing use case. Blind skill choice is a different decision. |
| Are the selected winners robust to new draws? | Keep a fully unseen implementation draw and a new instance panel. Use both for confirmation once the protocol is locked. | Repeated score profiles show patterns of stability on the existing panel, especially for CVRP. |
| What is the unit of uncertainty? | Pair by training seed and shared instance. Resample seeds and cases as clusters within the design strata. Keep cases handled by one generated program together when varying implementation draws. | Six seeds on one common panel provide six paired training comparisons. The 27 resampled combinations do not create 27 independent runs. |
| Does the effect depend on one difficult map type? | On a new panel cross a larger size with a new distribution. Report each stratum, the raw costs, runtime, invalid rates and best-of-three difference. | The pilot shows improvement on TSP and CVRP. Bin packing is an informative neutral result. |

## Reproduction

Run the following Python from this directory on the existing records. Nothing is written. Here `joint` is Skill-S Full and `native` is the adapted SkillOpt. Each aggregate row prints the mixed score, hindsight repeat, difference, matched-index sensitivity and training-selected repeat where available. In the pair counts `same` and `different` refer to the originating skill slot within one frozen set.

```python
import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from statistics import fmean as mean

base = Path("../lace-rounds-v1")
teams = json.loads((base / "frozen.json").read_text())["teams"]
scores = json.loads((base / "scores.json").read_text())["rows"]
for method in ("initial", "native", "joint"):
    rows = []
    for j, family in enumerate(("tsp", "cvrp", "bp")):
        c = Counter()
        for seed, t in teams.items():
            tags = t["tags"][method]
            programs = []
            for slot, slot_tags in enumerate(tags):
                for tag in slot_tags:
                    result = scores[tag]
                    panel = result["scores"][40*j:40*(j+1)]
                    if min(panel) == -100:
                        c["incomplete"] += 1
                        continue
                    programs.append((slot, result["code"][family], panel))
            for (s,h,p), (u,g,q) in combinations(programs, 2):
                k = "same" if s == u else "different"
                c[k] += 1
                c[k+"_matched"] += all(abs(x-y) < 1e-9 for x,y in zip(p,q))
                c[k+"_code"] += h == g
            mats = [[[scores[tag]["scores"][i] for tag in slot_tags] for slot_tags in tags]
                    for i in range(40*j,40*(j+1))]
            single = [mean(max(m[k]) for m in mats) for k in range(3)]
            mix = mean(max(x) for m in mats for x in product(*m))
            diag = mean(max(x) for m in mats for x in zip(*m))
            if method != "initial":
                d = json.loads(Path(f"calibrated/{method}/{seed}.json").read_text())
                slot = d["selection"][family]["base"]
                chosen = single[slot]
            else:
                chosen = None
            rows.append((seed, family, mix, max(single), mix-max(single), diag, chosen))
        print(method, family, dict(c))
    for group in ("all", "tsp", "cvrp", "bp", *teams.keys()):
        v = [r[2:] for r in rows if group == "all" or group in r[:2]]
        if method == "initial":
            v = [r[:-1] for r in v]
        print(method, group, [round(mean(x), 6) for x in zip(*v)])
```

