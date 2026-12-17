# Can two fixed TSP skills cover different maps?

This experiment studies handwritten guidance for designing a constructive TSP heuristic. A asks the agent to take the nearest city, B asks it to anticipate costly detours, and C asks it to follow city numbers. One model call produces one Python function. A common evaluator measures how far its closed tour travels on each map. Shorter is better.

## Read the results

Start with `results.md` for an interpretation in Chinese. `protocol.md` records the decision rules fixed before scoring. The original skill texts are in `skills/`. Each folder in `runs/` contains the exact Python returned by the model, its request and response metadata, and one CSV row per map. The unit of comparison is the same map, with identical city IDs and starting city for every skill.

## Data

The four public EoH-S TSP distributions combine 3 or 10 clusters with coordinate standard deviation 0.03 or 0.07. This experiment evaluates all 32 maps in each distribution. The agent never sees these maps during code generation. These are public training files from EoH-S, so benchmark exposure during model pretraining is unknown. `data/manifest.json` pins the source repository revision, the hashes of the four input files and the deterministic relabeling of cities.

## Reproduce

Use Python 3.10 or later in the Skill-S project. Start commands in this folder. NumPy is required only to re-extract the original archives, and Matplotlib is used for the summary plot.

1. To rebuild the included map data, run `python3 prepare.py /path/to/EoH-S/datasets/tsp`.
2. Scoring uses an isolated Python worker. On the study machine set `SKILL_S_WASI_RUNTIME` to the directory containing `runner.mjs` and the pinned `python312.wasm`. Alternatively, start Docker with a locally available `python:3.12-slim` image (or set `SKILL_S_WORKER_IMAGE`). Run `python3 score.py round1`, repeat for any saved confirmation rounds, then run `python3 analyze.py`. Reading the archived scores or regenerating the graph needs no model or worker.
3. To generate completions in a fresh copy of this folder, use an empty `runs/` directory, set `CITYU_API_KEY` in the environment, and run `python3 generate.py round1`. The model is CityU's `CS/DeepSeek-V4-Flash-FP8`. Credentials stay local. Previously saved responses to identical requests are reused.
4. Follow the round-1 condition in `protocol.md`. The scored confirmation folders are `confirmation2` and `confirmation3`, generated with different explicit seeds after detecting repeated provider completion IDs. The earlier `round2` and `round3` files document that issue. Every confirmation starts from the original prompt. No scores, earlier implementations or instance coordinates go back to the model. To plot the example routes, run `python3 example_tours.py` after `analyze.py`.

A/B comparisons average paired percentage changes, so a larger map does not dominate just because its route is longer. The best-per-map result reports what is possible after evaluating both functions on each instance. Using this number to route an unseen instance would require an additional selection rule.
