# Skill-S research handoff

The [17 December routing study](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/) is the current comparison. The original run was stopped before completion. The checkout contains source, frozen inputs and the opening skill texts. It has no active training state.

## Verify the checkout offline

Use macOS or Linux with Python 3.13 and Node.js 20 or later. The local check used Python 3.13.2 and Node.js 20.10.0. From the repository root, install Python dependencies once and run the two checks.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-study.txt
PYTHONPATH=src python -B -m unittest discover -s tests
python -B scripts/check_checkout.py
```

The checks need no API key. They compare the maps, task prompts, starter texts and code hashes, validate the training schedule and send a constant JSON response through the WASI worker. No heuristic search runs. On machines below the study's free-space floor, the verifier skips the training-specific check and still checks the pinned upstream files.

## What to open

| File | Purpose |
| --- | --- |
| [Study protocol](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/protocol.md) | Budget, data splits, selection rules, token matching and scoring |
| [Study settings](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/design.py) | Simple and detailed starters, CS, LS, LR, SYN and agent interfaces |
| [Frozen maps](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/panels.json) | Per task, 28 design, 12 selection and 40 test maps |
| [Evaluation 9 documents](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/inputs/checkpoint9-skills.json) | Three retained slots per method and start, seed 91801. A zero accepted step means the chain kept the starter |
| [Early jump analysis](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/first-jump.md) | A one-seed observation and possible explanations |
| [Inner loop](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/inner20.py) | Heuristic generation, retries, scoring and bounded WASI execution |
| [Outer loop](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/set20.py) | Candidate generation and selection of a three-skill set |
| [SkillOpt adapter](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/native20.py) | Routing task interface for the pinned Microsoft trainer |
| [Shared study code](outputs/fair-skill-study/) | fair_shared.py, assess.py and native_baseline.py |
| [Earlier diagnostics](outputs/fair-skill-study/diagnostics-dec14/) | opt_runner.py, et_runner.py, abc-dec15 and followup-dec16 |
| [Earlier baseline adapters](outputs/fair-skill-study/dec14-comparison/) | EvoSkill and Trace2Skill adaptations for the older three-task protocol |
| [Reading notes](outputs/fair-skill-study/reading/) | Research notes and supporting analysis scripts. Some links point to local archives |

The routing study uses TSP and CVRP. Each fresh evaluation generates 20 sequential drafts per problem. The design maps determine which draft survives. The agent sees the previous draft and its design feedback. The retained draft runs on the selection maps. There is a separate 80-map preview in [preview36](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/preview36/). Keep the final test maps out of optimization.

The full plan allows 189 training opportunities per method, starter and seed. Skill-S uses one common starter plus two variants, then 20 generations of three candidates with three independent implementations per text. SkillOpt uses three chains and 21 epochs per chain. These are planned budgets. The repository does not contain a completed 189-opportunity comparison.

For the next study, first check initialization across seeds. Compare both methods' texts with the same number of fresh implementations and the same aggregation rule. The old training curves use different summaries at evaluation 9. A second proposed comparison would give both methods the same SkillOpt warm start and count the initialization cost for both. The saved texts are inputs for analysis. No new warm-start or baseline run has been performed here.

## Dependencies and private data

- [Microsoft SkillOpt](https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60) is included under [third_party/SkillOpt](third_party/SkillOpt/) with the MIT license. The package files and default config come from the pinned Git revision.
- [CPython WASI](work/wasmtools/NOTICE) comes from safeloadai-runtime 0.1.0. The module and original license notices are in [work/wasmtools](work/wasmtools/). The harness verifies the binary digest.
- [CityU gateway](work/smoke_compare/cityu.py) and [backend](work/real_run/backend.py) support CITYU_API_KEY, comma-separated CITYU_API_KEYS or CITYU_KEYS_FILE pointing to a private file outside Git. Provide secrets only through the execution environment. Model calls cost money. The offline checks never need these settings.
- A new checkout starts without API logs, provider responses, SQLite databases, trained program archives, previous run directories, personal files or report PDFs. Historical analysis and publication scripts may need excluded archives. The launcher scripts assume the original workflow and prerequisites. Do not use them to check the installation.
- The original [manifest snapshots](provenance/) preserve the pre-export source hashes. The active manifests reflect relative checkout paths and the isolated starter dependency. The original prompts, datasets, routing score, candidate selection and budgets remain unchanged. The export adds Linux resource sampling. Keep at most two local evaluation workers and the 40.25 GiB training storage floor.

## Optional older baselines

The routing checkout works without external reference folders. The earlier EvoSkill and Trace2Skill adapters read template text from pinned checkouts. To supply those files, run the following commands from the repository root or point SKILL_S_REFERENCES at an existing reference directory. The earlier three-task adapters require a separate adaptation before a two-task comparison.

```sh
git clone --filter=blob:none --no-checkout https://github.com/Qwen-Applications/Trace2Skill.git references/Trace2Skill
git -C references/Trace2Skill checkout --detach 3d0b52a140f002a512930252b613c49048f7d5ac
git clone --filter=blob:none --no-checkout https://github.com/sentient-agi/EvoSkill.git references/EvoSkill
git -C references/EvoSkill checkout --detach 36f6f04952293d7054145550c2b9f0b0411bff1c
```
