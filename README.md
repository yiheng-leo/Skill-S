# Skill-S

**[Start here for the current routing study](HANDOFF.md)** · [TSP and CVRP code](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/) · [Frozen inputs](outputs/fair-skill-study/diagnostics-dec14/routing-dec17/panels.json)

The current comparison uses the higher-is-better routing score. The standalone framework below also supports bin packing and uses a loss to minimize.

## Standalone framework

Skill-S studies whether a set of design skills can guide an agent to construct
heuristics for traveling salesman, capacitated vehicle routing and online bin
packing tasks. The generators and inner loop run on Python 3.10 or later with
the standard library.

## Generate an instance

Run from the repository root. Each command prints one JSON object.

```sh
PYTHONPATH=src python3 -m skill_s.benchmarks tsp --size 20 --seed 1 --distribution clustered
PYTHONPATH=src python3 -m skill_s.benchmarks cvrp --size 50 --seed 2 --capacity 40
PYTHONPATH=src python3 -m skill_s.benchmarks bp --size 50 --seed 3 --capacity 100
```

TSP uses uniform points or Gaussian clusters in the unit square. CVRP size
counts customers; coordinate and demand index zero is the depot. Online bin
packing preserves the arrival order of integer item sizes drawn from a
Weibull distribution. Run dimensions and seeds determine each instance.
These are Skill-S generators; published reference datasets can differ.

## Inner heuristic design loop

`skill_s.agent.design_heuristic` takes a task description, a fixed skill, an
evaluation budget and two callables. `propose(prompt)` returns heuristic
source. `evaluate(source)` scores it on design instances and returns a loss
to minimize, or raises `InvalidCandidate` with feedback. The caller supplies
the model connection and execution environment. Each run starts fresh,
records its attempts, and returns its best valid heuristic.

## Outer loop and evaluation

From the repository root, inspect a run without contacting a model or starting Docker:

```sh
PYTHONPATH=src python3 -m skill_s.experiment --config configs/smoke.json --plan
```

A run generates one population of Markdown skills. Each candidate gets one fixed-skill
inner design run per family. The inner run chooses its best valid Python heuristic
on the design split. That frozen function produces a vector of per-instance gaps
on the separate selection split. Independent seeded splits are recorded in the
run manifest. The held-out test split is used only after the final survivor selection.

Each generation produces one child per population slot. CS and LS each have
probability 0.5. CS favors parent pairs whose per-instance gap profiles differ;
LS favors a parent with strong average performance. Parents retain their previously
measured profiles. From the combined pool, take the best individual, then repeatedly
add the skill that most improves the best-per-instance results, weighting families
equally. Uncovered instances have first priority during selection. Failed test
cases are recorded explicitly; a family mean is undefined if any case remains
uncovered by the whole set.

The standalone routing evaluators follow the AlgoEvo constructive task conventions.
The model writes standard-library Python functions receiving immutable tuples.
The TSP reference is nearest neighbor; CVRP uses nearest feasible customer with
a depot reload when needed. Online packing uses best fit as the reference.
The percent gap is 100 times (candidate cost / reference cost - 1); negative
is better than the reference. Each family has one held-out mean best-of-set gap.
Their equal-weight average is the final metric.

### Live smoke configuration

Use Python 3.10+ on macOS or Linux, a running Docker daemon and the worker image
specified in the config. Pull the image once with `docker pull python:3.11-slim`.
Set `OPENAI_MODEL` and `OPENAI_API_KEY` in the invoking shell. For a compatible
provider set `OPENAI_BASE_URL` to its API base (including the API version).
Only task/skill/heuristic prompts and evaluation feedback go to that endpoint.
Generated Python runs in a disposable container with disabled networking, a
read-only filesystem, and time and resource limits. The host replays decisions
to validate feasibility and compute the objective.

```sh
PYTHONPATH=src python3 -m skill_s.experiment --config configs/smoke.json --check
PYTHONPATH=src python3 -m skill_s.experiment --config configs/smoke.json --out runs/smoke-01
```

The smoke config uses two skills, one generation, two inner candidates per family
and 20 held-out instances. The preliminary config uses ten skills, ten offspring
and three inner candidates per family. Its initial generation count is one and can
be adjusted before running. Use the same command with `configs/preliminary.json`
and a fresh output path. The config counts are ordered TSP, CVRP, bin packing.

Reusing an output path with the same config and model resumes from completed
skill checkpoints. The manifest records splits, settings and reference objectives.
Each candidate JSON stores its exact skill text, operator, parent IDs, source
for the best heuristic per family, design trials and selection gaps.
`survivors.json` records population membership; `results.json` contains every
frozen skill's held-out gaps, the winners per instance and the family means.
Do not reuse a run directory after changing the experiment code.

Offline integration checks use fixed local functions to exercise the same search,
worker protocol, scoring and resume logic, without any service credentials:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```


### Matched TSP and CVRP experiment with optional experience cards

Run these offline checks from the repository root. The first selects original
Skill-S and the second selects the six-card variant. Both print the historical
and planned budgets without contacting a model.

```sh
python3 experiments/compare_cards.py --plan
python3 experiments/compare_cards.py --plan --experience-cards
```

Each candidate has three independent TSP and three CVRP design searches. A
search card records the measured gaps of its three drafts on the 16 design
instances, the retained draft, and a comparison with changed code excerpts
where available. LS receives the parent's six cards. CS receives six from
each of its two parents. Cards are built locally from earlier heuristic trials.
An unchanged survivor keeps its cards. The agent designing and revising a
heuristic still receives only the skill, task and inner-loop feedback.

The comparison requires the completed `runs/smoke-compare` archive for the exact
initial skills, design searches, selection results and 320 test instances.
When present, the sibling `runs/skillopt-compare` archive supplies frozen SkillOpt
scores. The command finds the original model gateway and bounded evaluator
using the runtime path recorded in the baseline archive. Use `--runtime` if
that directory has moved. Both modes reuse the original 180 generation-zero
heuristic drafts per repetition, count those drafts and tokens against the
budget, and allocate 540 new training drafts plus 270 fresh post-training
drafts. Output and input tokens are recorded separately because the added
parent evidence lengthens outer prompts.

To launch a paid run, replace `--plan` with `--run` and keep the desired mode
flag. Each mode uses its own output directory. Once all three repetitions
finish, `comparison.json` contains paired instance scores, family means and
resource counts. Reusing the earlier test set supports an exploratory paired
comparison; it has already informed the choice of this variant.
