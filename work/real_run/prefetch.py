"""Fetch the initial proposals into the same per-member cache used by the main run."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random

from backend import Backend
from skill_s.outer import proposal

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    try:
        os.nice(8)
    except PermissionError:
        pass
    run = args.run.resolve()
    backend = Backend(run, max_network=args.workers)
    def fetch(i):
        _, _, prompt = proposal([], i, random.Random(i))
        label = f'g000-s{i:03d}'
        return backend.model(prompt, run/'skills'/label/'proposal.json', kind='skill')
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(fetch, range(10)):
            if not result:
                raise RuntimeError('Empty initial proposal')
    print('All 10 initial proposals available.', flush=True)
