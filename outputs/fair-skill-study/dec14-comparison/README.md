# Skill-S mixed-task baseline adapters

This folder runs adapted EvoSkill and Trace2Skill training on **our** TSP, capacitated VRP and online bin packing data. It requires the local study assets. It does not download other benchmark tasks. The upstream checkouts remain unchanged. Both adapters read version-pinned upstream prompt files as data. They implement the training logic around the local Python heuristic evaluator. See [EvoSkill notes](evo_notes.md), [Trace2Skill notes](trace_notes.md) and the [frozen protocol](protocol.md) for differences from the SDKs and papers.

## Local use

The run directory is the source of the frozen experiment. The copy under `Skill-S/references/skill-s-adapters` points to it through an environment variable. From the copy, use the following commands in a shell on the project Mac.

```sh
cd "$HOME/Documents/Research/Skill-S/references/skill-s-adapters"
export SKILL_S_REFERENCES="$HOME/Documents/Research/Skill-S/references"
export SKILL_S_RESULTS="$HOME/Documents/Codex/2026-11-25/yeah/outputs/fair-skill-study/dec14-comparison"
py="$HOME/Documents/Research/Skill-S/.venv/bin/python"
"$py" -B experiment.py check
"$py" -B verify_matched.py
```

The first check validates the pinned reference checkouts, model, starter receipts, splits and test mapping. The second reads partial or completed receipts and verifies the score calculation and blind decisions. Neither check calls CityU. They require the original study files, including the archived shared evaluator one directory above the results, the project environment, Node and the existing local study runtime. These are local reproduction instructions. This is not a standalone public release.

## Training and evaluation

The only training command is `nice -n 12 "$py" -u -B experiment.py run`. It can spend CityU tokens on missing calls. It resumes from saved receipts and verifies the manifest. Do not start a second runner alongside a live job. The low-priority job limits concurrent model requests, executes scoring behind the common CPU lock, and monitors memory, available disk and CPU. A file named STOP in the results directory pauses new work at the next check. No credentials are stored in these adapters.

All six seed IDs 701, 702, 703, 801, 802, 803 use the same 84 design, 36 selection and 120 test cases. Common starting evaluations and final search seeds are matched. The internal sequences of training draws depend on the optimizer. The cap of 36 evaluation opportunities per seed is common. Duplicate handling, invalid edit policy, repeated evaluations and actual tokens differ. Unmodified baselines and checkpoints are kept in the study workspace.

- `experiment.py` locks each three-member set, obtains blind decisions and then runs test scoring. Existing Skill-S and SkillOpt decisions are retrospective and exclude test scores from the prompts.
- `verify_matched.py --require-complete` checks all six paired seeds. Exit code 2 flags mismatched outputs for identical programs across the two archives.
- `finalize.py --progress` checks the receipts, prepares training-only decisions and reports paired completed seeds. It does not train.
- `finalize.py` requires all seeds and produces results, audited usage counts, training choices and offline controls. `tokens.json` separates costs attributable to a method from newly logged physical calls.
- `identity_check.py --all` tests whether shuffling search identities reduces gain. `budget_check.py` compares three single-skill searches with one search per member. Read [the cost control](budget_plan.md) before interpreting these scores.
- `route_training.py` and `program_route.py` use validation results before and after code generation respectively. The latter requires every member to write a program. `member_check.py` recomputes both hindsight and practical scores after deleting each member.
- `selection_pilot.py` uses only archived first-generation development records. Its selection rules use the same proposal pool and do not replace the primary training algorithm.

The full report uses the same stable file name `output/pdf/Skill-S-2026-12-14-night-report.pdf` under the Codex workspace. The internal analysis notes are [the portfolio review](portfolio_reading.md), [the skills review](skill_reading.md) and [the noise diagnostic](identity_notes.md). Keep all private research materials, API receipts and prompts local.

