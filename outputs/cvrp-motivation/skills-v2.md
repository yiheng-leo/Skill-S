# CVRP motivation study · proposed second pair

Both skills construct closed, feasible routes and minimize total route length. At any step, select only a capacity-feasible unvisited customer. The driver returns automatically when no customer fits. Break exact ties by smaller city ID. Neither skill receives the instance distribution label.

## A · nearest feasible customer (reuse original 1A)

Visit the feasible unserved customer nearest to your current position. Apply the same rule when leaving the depot and after every delivery.

## B · save distance by sharing a depot trip

At the depot, look at every pair of distinct unserved customers whose combined demand fits in the vehicle. For each pair (i,j), compute the distance saved by serving both on a single depot trip instead of separately: d(0,i) + d(0,j) - d(i,j). Pick the pair with the largest saving. Resolve equal pair savings by the lexicographically smallest sorted pair of IDs. Visit its smaller-ID endpoint first. If no pair fits, visit the farthest unserved customer (smaller ID on ties).

Away from the depot, among feasible unserved customers j choose the one maximizing d(0,current) + d(0,j) - d(current,j). Break ties by smaller ID. Continue as long as a customer fits. This rule can serve three or more customers in a route when capacity permits.

## Evaluation

The first experiment motivates the proposed rule. Use fresh matched triplets of uniform, clustered, and high-demand instances for confirmation. Keep the depot, coordinates, capacity, and number of customers fixed between matched uniform and heavy maps. Report all paired distances, win counts, and average relative differences. A majority and an average advantage in opposite directions across groups would support the proposed crossover.
