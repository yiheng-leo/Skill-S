# CVRP motivation study · six fixed skill prompts

Each numbered pair compares two constructive decision rules. Give each prompt separately to the agent, together with the same CVRP interface. The objective is total closed-route distance. Use only currently known customer coordinates, demands, the depot, and remaining vehicle capacity. Apply the solver’s common automatic depot return when no unserved customer fits. Break residual ties by smaller customer ID. Do not supply distribution labels.

## Pair 1 · immediate distance versus remaining load

**1A.** At each step choose the nearest capacity-feasible unserved customer. Continue serving until no customer fits.

**1B.** At each step shortlist the three nearest capacity-feasible unserved customers, or all of them if fewer remain. Among them choose the one leaving the smallest remaining load capacity after service. Break ties by shorter immediate distance. Continue until no customer fits.

## Pair 2 · which customer anchors the route?

**2A.** When dispatching a fresh vehicle, visit the nearest feasible unserved customer to the depot first. For the rest of this route, choose the nearest feasible customer to the current customer. Continue until no customer fits. This intentionally reuses 1A, including its generated heuristic.

**2B.** When dispatching a fresh vehicle, visit the farthest feasible unserved customer from the depot first. For the rest of this route, choose the nearest feasible customer to the current customer. Continue until no customer fits.

## Pair 3 · extend this route or start the next?

**3A.** Choose the feasible unserved customer minimizing the additional closed-route distance if appended next: distance(current,j) + distance(j,depot) − distance(current,depot). From the depot this selects the nearest customer. Continue until no customer fits.

**3B.** Choose the feasible unserved customer minimizing distance(current,j) + distance(j,depot) − distance(current,depot); break ties by smaller city ID. Before serving that customer j, if away from the depot and distance(current,j) is greater than both distance(current,depot) and distance(depot,j), return to depot early and start a fresh route. Otherwise serve j. This tests whether resetting at a geographic break is worth an extra depot visit.
