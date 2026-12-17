# Skill-S | Experiments A, B and C

## What is being tested

A compares the set returned by Skill-S with the three exported texts of adapted SkillOpt, on the same simple starting text and 36 opportunities per seed. B expands the budget to 72 and 144 and adds a six-member parent population. C changes one part at a time. Changing which three texts leave a fixed archive tests the selector. Changing which proposals are made under the same online selection rule tests the complete proposal procedure, including prompts and feedback. Repeating one text in all three slots estimates the apparent value of sampling several programs from the same instructions.

The primary contrast is Skill-S minus SkillOpt in within-problem Gain at 36. Read it together with Set and Fixed. A larger Gain by itself can come from a weaker Fixed score. Every method gets fresh code for the end comparison. No selection is based on the confirmation panel. Every held-out comparison that chooses the winner after scoring is a retrospective estimate of the opportunity for improvement. It does not measure whether an agent can choose a skill before seeing results.

## Where to look

- [Plan](protocol.md), [readout](readout-plan.md) [robustness checks](robustness-plan.md) and [decision check](repeatability-plan.md) describe the choices made before scoring. `design.json` identifies the fixed inputs and source hashes.
- [Final report](../../../../output/pdf/Skill-S-ABC.pdf), [opportunity curves](../../../../output/Skill-S-ABC-curves.png) and [token curves](../../../../output/Skill-S-ABC-tokens.png) are published after verification. The report is one file, overwritten in place.
- [Data dictionary](tables/README.md) explains the result tables. The training files and provider records stay local. Do not upload the full experiment folder. The compact result tables do not contain raw prompts, keys or responses.
- The data and code panel are in the Skill-S workspace. This is an analysis directory within the study, requiring the parent study package and the pinned SkillOpt checkout. It is not a standalone package.

## Recompute locally from the completed logs

The following commands use no LM calls. Run in this directory. The progress check requires the project's isolated WASI worker, Node and Mac health probes. It reuses any verified program scores. The other analyses use saved records only. The statistics process lowers its own scheduling priority. Use the project's Python 3.13 environment for analysis, system Python with matplotlib for charts, and the desktop ReportLab runtime for typesetting.

```sh
project="$HOME/Documents/Research/Skill-S/.venv/bin/python"
pdfpython="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python"
"$project" -B core.py check
"$project" -B metrics_abc.py
"$project" -B ledger.py
"$project" -B replay_abc.py
"$project" -B tables_abc.py --boot --final
"$project" -B paired_view.py --final
"$project" -B historical.py
"$project" -B exposure.py --final
"$project" -B checkpoints.py
"$project" -B sensitivity_abc.py
"$project" -B text_audit.py
"$project" -B diagnose_pool.py
"$project" -B same_text_case.py
"$project" -B replication.py
"$project" -B repeatability.py
"$project" -B regroup.py --final
"$project" -B behavior_abc.py --final
"$project" -B case_audit.py --final
"$project" -B failure_audit.py --final
"$project" -B fallback.py --final
"$project" -B packing_check.py
"$project" -B packing_bounds.py --verify
"$project" -B audit_abc.py --final
python3 -B curve_plot.py
python3 -B seed_plot.py 144
"$pdfpython" -B make_report.py
```

The bin packing bounds are an exploratory diagnostic. Run `packing_bounds.py` without `--verify` to regenerate the integer certificates. Verification alone requires no optimizer or model access.

**Paid training is separate.** `batch.py` runs serial tasks per seed under locks, and invokes the original CityU client. `core.py` checks the starter, inputs and model identity. `candidates.py` implements the adaptive three-member run, reserve-parent variant and independent proposals. `selection.py` reconstructs the generation survivors and archive ablations. `readout.py` locks exported texts before any new code is generated. These files do not guarantee identical text from an external model on a later day. The request logs let the analysis be reproduced exactly without resampling.

For the full protocol each seed uses three separate SkillOpt schedules. From low to high, the jobs at each cap are `opt`, `set`, `wide`, `random`, then `test`. A higher cap extends the same three non-SkillOpt trajectories. The first three seed IDs reuse earlier 36 and 72 training outputs for SkillOpt and Skill-S only. The test jobs are independent of training and can be interleaved after all four exports for a given cap exist. Stopping gates are local storage, CPU, memory, provider and spend limits, never an observed performance gap.

## References used for design

[SkillOpt default settings, p. 8](https://arxiv.org/pdf/2605.23904#page=8) and its [pinned upstream trainer](https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60) inform the baseline. [GEPA, Appendix E](https://arxiv.org/pdf/2507.19457#page=27) motivates anchoring the comparison to a baseline. [GraphSkillEvo, Figure 3](https://arxiv.org/pdf/2609.21749#page=7) illustrates plots against tokens. Our sampling unit differs from a rollout in these papers. The shaded intervals in this study are ±1 sample standard deviation across the same paired seeds.

