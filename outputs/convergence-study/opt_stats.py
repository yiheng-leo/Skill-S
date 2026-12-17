"""Count actual native candidate and optimizer costs after both baseline arms finish."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean
ROOT=Path(__file__).resolve().parent
def run():
    usage=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines()]
    report={}
    for folder,arm in [('opt','skillopt'),('opt-full','skillopt-full')]:
        report[arm]={}
        for seedpath in sorted((ROOT/folder).glob('seed-*')):
            seed=seedpath.name.split('-')[1]
            chains=[json.loads(f.read_text()) for f in sorted(seedpath.glob('chain-*/history.json'))]
            initial=[r['tag'] for c in chains for r in c[:1]]
            evals=[json.loads(f.read_text())['tag'] for f in seedpath.glob('chain-*/members/*.json')]
            actor=[u for u in usage if any(u['path'].startswith(f'calls/{t}/inner/') for t in set(evals))]
            optim=[u for u in usage if u['path'].startswith(f'calls/{arm}/{seed}/') and '/optimizer/' in u['path']]
            report[arm][seed]=dict(chains=len(chains),candidate_slots=sum(map(len,chains)),unique_evaluations_including_paired_initial=len(set(evals)),actions=dict(Counter(r['action'] for c in chains for r in c)),optimizer_calls=len(optim),executor_calls_including_paired_initial=len(actor),paired_initial_calls=sum(any(u['path'].startswith(f'calls/{t}/') for t in initial) for u in actor),cost_with_initial={k:sum(u[k] for u in optim+actor) for k in ('input_tokens','output_tokens')})
    (ROOT/'opt'/'budget-details.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__': run()
