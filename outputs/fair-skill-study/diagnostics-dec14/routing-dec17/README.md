# Skill-S and SkillOpt on TSP and CVRP

**[Source checkout guide](../../../../HANDOFF.md)** · [Protocol](protocol.md) · [Opening skills](inputs/checkpoint9-skills.json) · [Early jump analysis](first-jump.md)

The original run stopped early. The following documentation describes the planned report archive. Its final tables and complete run histories are absent from this checkout. Use the source checkout guide for offline verification.

## Planned report archive

This is the data companion for the H20 comparison. To check the final scores after extracting the zip, use `python3 verify_tables.py` with Python 3.10 or later. It reads only local CSV and JSON files, uses the standard library, and makes no model requests. It verifies the scores printed in the tables. It does not repeat provider calls.

## What was tested

Both methods in a pair start with the same single skill. The two starting documents are in `starters/`. Simple and detailed are separate conditions. The three paired seeds are 91801, 91802 and 91803. One seed reuses the same 80 final cases as the other seeds. The seeds measure training and implementation variability on this panel. They do not create independent test panels.

`protocol.md` gives the original plan. `design.json` and `training.json` identify the model, fixed task interfaces, operator prompts, SkillOpt revision and source hashes. `panels.json` gives all inputs, including the test maps. `run-notes.md` records operational interventions. These inputs and the frozen outputs support an audit of this run. LLM samples may vary on a rerun even with the same request seed.

One evaluation writes 20 TSP drafts and 20 CVRP drafts. Each new draft sees the same skill, the previous draft and design feedback. In each family separately, the valid design results on 28 maps decide which single program to keep. Count failed cases first, then compare mean scores and break ties in favor of earlier drafts. The kept program is applied to 12 separate selection maps. After training, three independent implementations of each of the three exported skills are evaluated on 40 test maps per family. Neither optimizer sees test scores.

The method codes are `set` for Skill-S and `opt` for SkillOpt. `equal` means 189 opportunities per method, seed and starter. `tokens` means the matched-cost comparison for seeds 91802 and 91803. The latter can share a checkpoint with `equal`. Do not add logical costs across the two views. `seed1-budget.json` records the seed 1 calibration. The files under `budget/` show every token-matching decision, residual gap and bracket cost. No score enters that decision.

## How to read the scores

- The reference takes the nearest feasible next node. On a valid route the score is 100 times the ratio of reference length to achieved length minus 100. Higher is better. A score of 10 means a ratio of 1.10, not a 10 percent distance reduction. Invalid test output gets -100 in the main analysis. The sensitivity check changes the same failed test scores to zero. It never reruns training or replaces a selected draft.
- For each map, average the three program scores for each skill. Set keeps the highest of the three skill averages on each map and averages the 40 winning values. Fixed chooses one slot with the highest 40-map average for that family. Gain is Set minus Fixed. Both use the answers retrospectively. The two families receive equal weight in the overall score.
- Held Set chooses a slot on a map using two draws and scores it on the third. Held Fixed chooses a single slot for that family using two draws and scores it on the third. Rotate over the three choices of withheld draw. Ties share the outcome equally. This measures repeatability on the same maps. The column `blind` instead uses only selection maps to choose a single slot per family, before seeing test scores. It does not learn an instance router.
- A unique win means one slot's three-draw mean beats both others. A strict win means the same slot beats both others for each of the three corresponding draws. The latter is stronger. Ties use a tolerance of 1e-9.
- A paired difference is Skill-S minus SkillOpt under the same seed, starter and budget. The standard deviation (sd) is the sample SD across the paired differences. Two or three pairs have very limited precision.

## File guide

| File | Contents |
| --- | --- |
| scores.csv | Test scores by starter, comparison, seed, method, penalty and family. The all row averages family scores and sums counts. |
| instances.csv | Three raw test scores and the slot mean on each map. The top, fixed and gain columns repeat on the three slot rows of each map. |
| contrasts.csv | Paired means, differences, sample SD, range and win counts. |
| budgets.csv | Per-method costs if run alone, with shared work charged to both methods. Opportunities include duplicate or skipped candidates. Actual counts distinct evaluated implementations. Tokens include prompt and completion. |
| receipts.csv | Actual metered model responses. Shared starts and identical cached requests are counted just once. Provider errors without a token receipt are outside this count. |
| training.csv | Incumbent training traces, one record every nine opportunities. Skill-S averages three training implementations per skill. Native SkillOpt stores one per proposed document. Compare methods using the independent final readout. |
| depths.csv | H1 through H20 design means for all fresh evaluations within the 189 budget. Mean raw scores include failed cases. The selected score follows the retention rule. The timeout flag refers to the first reported design error of a draft. |
| starters.csv | Each starting document's first, second and last drafts, winning draft and selection scores. These draws are shared by both methods. |
| origins.csv | Skill-S proposal source, parents, transfer donor and survival for the initial 189 opportunities. The donor may already have left the current set. |
| final-skills/ | Exact skill text per starting condition, seed, method, block count and slot. Block count 21 corresponds to 189 opportunities. |

The zip excludes API credentials, model conversations and executable generated programs. The original local records retain the latter two for audit. Treat skill documents as experimental outputs.

## Additional check prompted by the early readout

In the separate 36-opportunity preview, the weakest Simple-start TSP skill by family mean won on several individual maps. The file `specialists.csv` checks every slot in every run by the same rule. For `all_combinations`, the lowest score of this slot's three implementations must exceed the highest score of all six implementations of the other slots on that map. The clean count excludes any map with a failed test result in any slot. `change` is the drop in Set if the slot is removed and each map can choose between the other two. This is a follow-up description of complementarity, separate from the prespecified metrics. Slot labels may represent different learned skills across seeds and starting conditions. The primary and early test panels are disjoint.

## Checking the figures

The two training figures use every recorded checkpoint through 189 opportunities, including decreases. For the token chart each line holds its most recent checkpoint at or below the indicated training cost. The three-seed mean is evaluated over the interval common to all six runs within a starting condition. Flat sections can simply be gaps between stored checkpoints. The comparison by test performance at a matched token budget uses the separate extension rule for seeds 2 and 3 only.

`selection.csv` contains the 12 validation scores per task, slot and test-time implementation. The Blind rule uses these scores alone to choose a slot, without using test outcomes. In the sensitivity check only invalid test outputs are rescored. In `early36/` the frozen skill references and their separate results support independent verification of the early case study. The per-seed contribution checks, all scored metrics including Blind, and the paired comparisons are recomputed by `verify_tables.py`.

## Shared starting point and the training graph

The dark point at three opportunities is the shared S0 text averaged over three searches. At nine opportunities the metric switches to a per-map maximum over the three retained slots. The dashed segment connects two different summaries. It is not an estimate of the improvement caused by text edits alone. The training chart is descriptive. Skill-S averages three implementation draws per text during training, while the native SkillOpt trainer keeps one implementation per chain. To quantify this distinction, `one_program_mean` in `training.csv` scores all 27 choices of one draw per Skill-S slot, averaging over choices. This retrospective diagnostic leaves the selected texts unchanged. It was added after viewing the early trajectories. Fresh evaluation of the frozen skill texts is the main comparison.

`training_vectors.csv` contains the 24 saved selection results per program at each checkpoint. Each row belongs to one slot and implementation draw. Columns tsp01 to tsp12 and cvrp01 to cvrp12 follow the two selection lists in `panels.json`. S0 has three rows per starter and paired seed. Other checkpoints have nine Skill-S rows and three SkillOpt rows. The included verifier independently reconstructs the common start, the two saved-program curves and this diagnostic from those rows.
