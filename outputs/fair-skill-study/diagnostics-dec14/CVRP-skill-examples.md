# What the agent received for CVRP at H1

Seed 91401. Each request contained the same system message and task description, followed by exactly one skill. The headings below are for the reader. The prompt and skill text come from the stored requests.

## System message

Write a deterministic compact Python heuristic.

## Task description shared by all three requests

Write select_next_node(current, depot, unvisited, capacity_left, demands, distances) -> int.
Minimize total closed route length. unvisited contains only capacity-feasible customers.
You may choose depot=0 for an early return when away from it. If no customer fits,
the evaluator returns to the depot automatically and reloads. demands[i] is demand.
Use Python 3.10+ and its standard library. Inputs are Python scalars and immutable tuples; treat them as read-only. Return deterministic decisions.
Use the fixed skill below to write a feasible constructive heuristic. Return only compact Python code. No third-party packages or external state.
Fixed skill:

## Simple skill

Take a feasible action with low immediate cost. If two options are close, prefer the one that leaves more useful choices for the remaining work. Only use visible information. Check that the decision is valid at the beginning and end.

## Detailed A, strict

Choose a first action by comparing greedy completions when pending work is visible. Recompute at each call. Implement the following pseudocode faithfully even on revisions. Evaluate complete trajectories using unmodified distance.
For an arriving item x with no future list, the action is a placement. Input bins is a tuple of feasible remaining capacities. The last option is fresh. Preserve room by choosing the tightest fit. Output one priority per option, higher wins. Use exactly [-b for b in bins]. This already prefers a used option to a fresh one.
For known jobs U = list(unvisited), d = distances. Minimize cost. Break ties by smaller job ID. Define limited at implementation time by presence of a capacity parameter in the required signature. Without it omit all load operations. Define home = depot.
When demands appears in the signature, your first guard before any simulation must be:
    if current != depot: return min(unvisited, key=lambda k: (distances[current][k], k))
With no demands argument always skip this guard. U is a list copied from an immutable tuple.
OTHERWISE always run the simulation, even away from home if unlimited. For a limited call here, full = capacity_left (there is no need to compute full from demands).
For every j in U:
    pending = U.copy(); remove j from pending
    pos = j; cost = (1) * d[current][j]
    if limited: left = full - demands[j]
    while pending:
        F = all of pending if unlimited, else jobs k in pending with demands[k] <= left
        if F is empty: cost += d[pos][home]; pos = home; left = full; continue
        k = argmin over F of d[pos][k]
        cost += d[pos][k]; pos = k; remove k from pending
        if limited: left -= demands[k]
    value[j] = cost + d[pos][home]
Return j minimizing value[j]. Only the first action is executed. Do not change the scoring direction or use invisible jobs.

## Detailed B, strict

Choose a first action by comparing greedy completions when pending work is visible. Recompute at each call. Implement the following pseudocode faithfully even on revisions. Trust the first step more by charging its distance twice.
For an arriving item x with no future list, the action is a placement. Input bins is a tuple of feasible remaining capacities. The last option is fresh. If it is the only choice output [0]. For each used option i, copy bins to a list, subtract x at i, include 0, sort and find the largest adjacent difference G. Minimize (G, bins[i]-x, i) lexicographically. Output 1 for the winning used index and 0 for all other indices including fresh.
For known jobs U = list(unvisited), d = distances. Minimize cost. Break ties by smaller job ID. Define limited at implementation time by presence of a capacity parameter in the required signature. Without it omit all load operations. Define home = depot.
When demands appears in the signature, your first guard before any simulation must be:
    if current != depot: return min(unvisited, key=lambda k: (distances[current][k], k))
With no demands argument always skip this guard. U is a list copied from an immutable tuple.
OTHERWISE always run the simulation, even away from home if unlimited. For a limited call here, full = capacity_left (there is no need to compute full from demands).
For every j in U:
    pending = U.copy(); remove j from pending
    pos = j; cost = (2) * d[current][j]
    if limited: left = full - demands[j]
    while pending:
        F = all of pending if unlimited, else jobs k in pending with demands[k] <= left
        if F is empty: cost += d[pos][home]; pos = home; left = full; continue
        k = argmin over F of d[pos][k]
        cost += d[pos][k]; pos = k; remove k from pending
        if limited: left -= demands[k]
    value[j] = cost + d[pos][home]
Return j minimizing value[j]. Only the first action is executed. Do not change the scoring direction or use invisible jobs.

