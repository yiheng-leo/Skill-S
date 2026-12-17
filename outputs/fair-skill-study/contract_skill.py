"""A short typed skill renderer. Keep public interface constraints separate from mutable choices."""
from skills_train import ROOT, write_json
from itertools import product
from statistics import fmean
import json

def render(weight='1', next_rule='d[pos][k]', pack='tight', away='d[current][k]', note=''):
    # Only consult observable state. Avoid executable solver code.
    streaming='''For an arriving item x with no future list, the action is a placement. Input bins is a tuple of feasible remaining capacities. The last option is fresh.'''
    if pack=='tight':
        streaming+=''' Preserve room by choosing the tightest fit. Output one priority per option, higher wins. Use exactly [-b for b in bins]. This already prefers a used option to a fresh one.'''
    elif pack=='gap':
        streaming+=''' If it is the only choice output [0]. For each used option i, copy bins to a list, subtract x at i, include 0, sort and find the largest adjacent difference G. Minimize (G, bins[i]-x, i) lexicographically. Output 1 for the winning used index and 0 for all other indices including fresh.'''
    else: raise ValueError(pack)
    return f"""Choose a first action by comparing greedy completions when pending work is visible. Recompute at each call. Implement the following pseudocode faithfully even on revisions. {note}
{streaming}
For known jobs U = list(unvisited), d = distances. Minimize cost. Break ties by smaller job ID. Define limited at implementation time by presence of a capacity parameter in the required signature. Without it omit all load operations. Define home = depot.
IF limited AND current != home: return k in U minimizing {away}.
OTHERWISE always run the simulation, even away from home if unlimited. For a limited call here, full = capacity_left (there is no need to compute full from demands).
For every j in U:
    pending = U.copy(); remove j from pending
    pos = j; cost = ({weight}) * d[current][j]
    if limited: left = full - demands[j]
    while pending:
        F = all of pending if unlimited, else jobs k in pending with demands[k] <= left
        if F is empty: cost += d[pos][home]; pos = home; left = full; continue
        k = argmin over F of {next_rule}
        cost += d[pos][k]; pos = k; remove k from pending
        if limited: left -= demands[k]
    value[j] = cost + d[pos][home]
Return j minimizing value[j]. Only the first action is executed. Do not change the scoring direction or use invisible jobs."""
def condition(w):
    return render() if w=='complete' else render('2',pack='gap')
def main():
    import fair_shared as env
    out=ROOT/'wiki-study'/'detail'
    plan={w:condition(w) for w in ('complete','weighted')}
    path=out/'contract.json'
    if path.exists():assert json.loads(path.read_text())==plan
    else:write_json(path,plan)
    for r,w in product(range(1,6),plan):
        rec=env.evaluate(f'fair-instruct/{w}/contract/{r}',plan[w])
        print(w,r,[round(fmean(rec['design'][i::3]),3) for i in range(3)],flush=True)
if __name__=='__main__':main()
