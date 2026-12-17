def select_next_node(current, depot, unvisited, capacity_left, demands, distances):
    if not unvisited:
        return depot
    
    best_j = None
    best_cost = None
    
    for j in unvisited:
        if demands[j] > capacity_left:
            continue
        cost = distances[current][j]
        if best_j is None or cost < best_cost or (cost == best_cost and j < best_j):
            best_j = j
            best_cost = cost
    
    if best_j is None:
        return depot
    
    if current != depot:
        d_current_depot = distances[current][depot]
        d_depot_j = distances[depot][best_j]
        d_current_j = distances[current][best_j]
        
        if d_current_j > d_current_depot and d_current_j > d_depot_j:
            return depot
    
    return best_j
