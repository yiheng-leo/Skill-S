# Can we choose a generated program before seeing a test score?

Exploratory, post hoc follow-up to blind routing. It costs more than selecting a skill by text alone. All three skills must write their programs first. We reuse the exact programs generated during final evaluation. No changes to training, seeds or earned scores. For every method and seed, report all the following choices under an identical limit.

1. Take the three fresh searches for each final skill. Use the already saved 12 selection scores per problem per draw. Average across the three searches before choosing. Pick the strongest skill for each problem and use it on every test instance of the same problem.
2. Use that same validation profile with the five nearest maps among the 12, based on the same standardized features as route_training.py. Break ties with the family selection means then slot order. The next arriving items of an online bin packing stream remain hidden.
3. Apply the same two rules independently per program draw. Compare per-draw routing to choosing one skill for all three draws. This measures the effect of changing a generated heuristic while the guiding skill is held fixed. Keep this separate from the primary three-draw metric.
4. Diagnostics for every method. Count changes from a single fixed skill per problem. Report the win, tie, loss frequency and score difference on exactly those instances. For bin packing the legal one-item features cannot describe the full stream.

No test outcome is read by the code that constructs the choices. Test outcomes were already available for the two original methods when writing this plan. These data are a sanity check on the same 120 cases, not new confirmation. No extra LLM calls.
