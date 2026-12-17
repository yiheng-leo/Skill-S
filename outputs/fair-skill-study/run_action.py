"""Independent development pilot for action feedback with a fixed promotion rule."""
import json
from concurrent.futures import ThreadPoolExecutor
from statistics import fmean
import time

import assess
import fair_shared as h
from run_study import ROOT, train

OUT = ROOT / 'action-pilot'
NREPS = 2


def load(path):
    return json.loads(path.read_text())


def prefix_docs(seed, variant):
    if variant == 'action':
        return [doc['skill'] for doc in load(ROOT/'action'/f'seed-{seed}'/'r3.json')['docs']]
    st = load(ROOT/'skills'/f'seed-{seed}'/'state.json')
    members = {m['id']: m for m in st['members']}
    snapshot = st['rounds'][3]
    assert snapshot['generation'] == 3 and snapshot['slot'] == 2
    return [members[key]['skill'] for key in snapshot['retained']]


def pilot():
    checks = [(f'action-{seed}', ['action_train.py', str(seed), '--rounds', '3'])
              for seed in assess.SEEDS]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(train, checks))
    while any(not (ROOT/'skills'/f'seed-{s}'/'state.json').exists() or
              len(load(ROOT/'skills'/f'seed-{s}'/'state.json')['rounds']) < 4 for s in assess.SEEDS):
        time.sleep(10)
    texts = {m:{str(s):prefix_docs(s,m) for s in assess.SEEDS} for m in ('ordinary','action')}
    if (OUT/'frozen.json').exists() and load(OUT/'frozen.json') != texts:
        raise ValueError('Pilot texts changed after freeze')
    assess.write(OUT/'frozen.json', texts)
    # The module runs here in its own process; the confirmation itself uses the original settings.
    original = assess.OUT, assess.PANEL_KEY, assess.NCASES
    assess.OUT, assess.PANEL_KEY, assess.NCASES = OUT, 'fair-action-decision-pilot-1212-v1', 12
    panel = assess.make_panel(h.benchmarks)
    assess.write(OUT/'instances.json', panel)
    def draw(job):
        method, seed, slot, rep = job
        text = texts[method][str(seed)][slot]
        tag = f'fair-actionpilot-draw/{seed}/{slot}/{rep}/{assess.digest(text)[:24]}'
        rec = h.evaluate(tag,text)
        scores, errors = assess.score_draw(rec['sources'],panel,h)
        return job, dict(tag=tag,scores=scores,errors=errors)
    with ThreadPoolExecutor(3) as pool:
        results = dict(pool.map(draw, [(m,s,i,r) for s in assess.SEEDS for r in range(1,NREPS+1)
                                      for i in range(3) for m in texts]))
    methods = {}
    for m in texts:
        byseed = {}
        for seed in assess.SEEDS:
            per = [[fmean(row) for row in zip(*(results[m,seed,i,r]['scores'] for r in range(1,NREPS+1)),strict=True)]
                   for i in range(3)]
            byseed[str(seed)] = fmean(max(row) for row in zip(*per, strict=True))
        methods[m] = byseed
    diffs = {str(s):methods['action'][str(s)]-methods['ordinary'][str(s)] for s in assess.SEEDS}
    delta = fmean(diffs.values())
    decision = delta >= .5 and sum(v > 0 for v in diffs.values()) >= 2
    assess.write(OUT/'draws.json', [{'job':list(k),**v} for k,v in results.items()])
    assess.write(OUT/'results.json', dict(delta=delta,by_seed=diffs,promote=decision,methods=methods,
                                         threshold='delta >= 0.5 and wins >= 2 of 3'))
    print('Action development pilot:', delta, diffs, 'promote', decision, flush=True)
    assess.OUT, assess.PANEL_KEY, assess.NCASES = original
    return decision


def confirm():
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(train, [(f'action-full-{s}', ['action_train.py', str(s),'--rounds','11'])
                             for s in assess.SEEDS]))
    while not (ROOT/'final-documents.json').exists():
        time.sleep(15)
    docs = load(ROOT/'final-documents.json')
    docs['Skill-S'] = {str(s):[r['skill'] for r in load(ROOT/'action'/f'seed-{s}'/'final.json')['docs']]
                       for s in assess.SEEDS}
    assess.OUT = ROOT/'action'/'confirmation'
    p = assess.OUT/'final-documents.json'
    assess.write(p,docs)
    assess.lock(p)
    assess.run(3)
    print('Action-feedback confirmation complete', flush=True)


if __name__ == '__main__' and pilot():
    confirm()
