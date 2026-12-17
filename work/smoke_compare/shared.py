"""Fixed smoke-compare instance splits and a single low-priority WASI evaluator."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import sys
import threading

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get('SKILLS_RESEARCH_ROOT', str(Path(__file__).resolve().parents[2])))
sys.path.extend([str(REPO / 'src'), str(HERE.parent / 'real_run')])
from skill_s import benchmarks
from skill_s.evaluation import reference_cost
from skill_s.experiment import save, score_source

GROUPS = ('tsp_id', 'tsp_ood', 'cvrp_id', 'cvrp_ood', 'bp_transfer')
FAMILY = dict(zip(GROUPS, ('tsp', 'tsp', 'cvrp', 'cvrp', 'bp'), strict=True))
SIZES = (20, 50)
SPLITS = {'design':16, 'selection':32, 'practice':16, 'test':64}
_THREAD_GATE = threading.Semaphore(1)
_PRIORITIZED_PID = None


def configure_worker(directory):
    """Record a run-wide gate path, inherited by every child experiment process."""
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ['SKILLLAB_SMOKE_WASI_LOCK'] = str(root / '.smoke-compare-wasi.lock')


@contextmanager
def _lock(path):
    with path.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def worker(source, cases):
    """Evaluate through the original bounded WASI/replay pipeline, one child at a time."""
    global _PRIORITIZED_PID
    from backend import worker as wasi
    path = Path(os.environ.get('SKILLLAB_SMOKE_WASI_LOCK', HERE / '.smoke-compare-wasi.lock'))
    with _THREAD_GATE, _lock(path):
        if _PRIORITIZED_PID != os.getpid():
            if hasattr(os, 'getpriority') and hasattr(os, 'setpriority'):
                priority = os.getpriority(os.PRIO_PROCESS, 0)
                if priority < 10:
                    try:
                        os.setpriority(os.PRIO_PROCESS, 0, 10)
                    except PermissionError:
                        # Sandboxed hosts can prohibit changing even one's own nice
                        # value. The process-wide file gate still limits CPU work.
                        pass
            _PRIORITIZED_PID = os.getpid()
        return wasi(source, cases)


def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                     allow_nan=False).encode()
    return sha256(raw).hexdigest()


def _cases(seed, split, key, n):
    family = FAMILY[key] if split == 'test' else key
    result = []
    for i in range(n):
        case_seed = random.Random(f'smoke-compare:{seed}:{split}:{key}:{i}').getrandbits(64)
        size = SIZES[i % len(SIZES)]
        if family == 'tsp':
            kind = 'clustered' if key == 'tsp_ood' else 'uniform'
            case = benchmarks.tsp(size, seed=case_seed, distribution=kind)
        elif family == 'cvrp':
            case = benchmarks.cvrp(size, seed=case_seed, capacity=25 if key == 'cvrp_ood' else 40)
        else:
            case = benchmarks.bin_packing(size, seed=case_seed, capacity=100, shape=3., scale=40.)
        result.append(case)
    return result


def make_data(directory, seed=20261205):
    """Return all split instances, reference costs, and ordered (test group, index) pairs."""
    root = Path(directory).resolve()
    configure_worker(root)
    keys = {'design': ('tsp','cvrp'), 'selection': ('tsp','cvrp'),
            'practice': ('tsp','cvrp','bp'), 'test': GROUPS}
    data = {split:{key:_cases(seed,split,key,SPLITS[split]) for key in groups}
            for split,groups in keys.items()}
    refs = {split:{k:[reference_cost(x) for x in cases] for k,cases in groups.items()}
            for split,groups in data.items()}
    test_order = [(g,i) for g in GROUPS for i in range(len(data['test'][g]))]
    seeds = [c['seed'] for groups in data.values() for cases in groups.values() for c in cases]
    if len(seeds) != len(set(seeds)):
        raise ValueError('Instance seed collision across splits.')
    manifest = {'version':1, 'seed':seed, 'sizes':list(SIZES), 'counts_per_group':SPLITS,
                'test_order':[list(x) for x in test_order], 'instances':data,
                'reference_objectives':refs,
                'normalization':'100 * (objective / reference - 1), lower is better',
                'references':{'tsp':'nearest unvisited customer','cvrp':'nearest feasible customer',
                              'bp':'online best fit'},
                'conditions':{'tsp_ood':'clustered locations, same sizes',
                              'cvrp_ood':'capacity 25, same uniform locations and demand law as capacity 40',
                              'bp_transfer':'integer Weibull(shape=3, scale=40), capacity 100; unseen during source training'}}
    path = root / 'data-manifest.json'
    with _lock(root / '.manifest.lock'):
        if path.exists():
            if json.loads(path.read_text()) != manifest:
                raise ValueError(f'Dataset or reference changed at {path}')
        else:
            save(path,manifest)
    return data, refs, test_order


def score_portfolio(directory, sources, test_cases, test_refs, *, workers=2):
    """Return group -> slot -> three rows of individual held-out percentage gaps."""
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    if set(test_cases) != set(GROUPS) or set(test_refs) != set(GROUPS):
        raise ValueError('Expected all five held-out test conditions.')
    if len(sources) != 10:
        raise ValueError('A frozen portfolio must contain ten skill slots.')
    for slot, families in sources.items():
        if set(families) != set(FAMILY.values()) or any(len(rows) != 3 for rows in families.values()):
            raise ValueError(f'Expected three source strings per frozen slot and family at {slot}.')
        if any(s is not None and not isinstance(s,str) for rows in families.values() for s in rows):
            raise ValueError(f'Invalid source at {slot}.')
    for group in GROUPS:
        if len(test_cases[group]) != 64 or len(test_refs[group]) != 64:
            raise ValueError(f'Expected 64 paired cases and references for {group}.')
    signature = _digest([1,sources,test_cases,test_refs])
    end = root/'test-scores.json'
    if end.exists():
        old = json.loads(end.read_text())
        if old['signature'] != signature:
            raise ValueError(f'Frozen skills, cases or references changed at {end}')
        return old['gaps']
    cache = root/'scored-test-batches'
    cache.mkdir(exist_ok=True)
    def read_batch(source, group, start):
        cases = test_cases[group][start:start+16]
        refs = test_refs[group][start:start+16]
        sig = _digest([1,source,cases,refs])
        path = cache/f'{sig}.json'
        if path.exists():
            old = json.loads(path.read_text())
            if old['signature'] != sig or len(old['gaps']) != len(cases):
                raise ValueError(f'Inconsistent test batch cache at {path}.')
            return old['gaps']
        gaps,error = score_source(source,cases,refs,worker)
        if any(v is not None and not math.isfinite(v) for v in gaps):
            raise ValueError('Nonfinite evaluation gap.')
        save(path,{'signature':sig,'group':group,'start':start,'gaps':gaps,'error':error})
        return gaps
    scores = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for group, family in FAMILY.items():
            # Identical programs keep each slot and replicate identity and need one replay.
            distinct = dict.fromkeys(s for families in sources.values() for s in families[family])
            jobs = {s:[pool.submit(read_batch,s,group,i) for i in range(0,64,16)] for s in distinct}
            rows = {s:[v for batch in future_batches for v in batch.result()]
                    for s,future_batches in jobs.items()}
            scores[group] = {slot:[rows[s] for s in families[family]] for slot,families in sources.items()}
    save(end,{'signature':signature,'gaps':scores})
    return scores
