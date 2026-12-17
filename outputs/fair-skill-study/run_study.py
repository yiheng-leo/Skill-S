"""Run the matched experiment through a single independent confirmation."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import assess

ROOT = Path(__file__).resolve().parent


def train(job):
    name, args = job
    folder = ROOT / 'logs'
    folder.mkdir(exist_ok=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', PYTHONUNBUFFERED='1')
    with (folder / (name + '.log')).open('a') as log:
        result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                                stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{name} stopped; inspect {name}.log')
    print('Finished training', name, flush=True)


def main():
    jobs = []
    for seed in assess.SEEDS:
        jobs.append((f'skills-{seed}', ['skills_train.py', str(seed)]))
        jobs.extend((f'skillopt-{seed}-{slot}', ['native_baseline.py', str(seed), str(slot)])
                    for slot in range(3))
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(train, jobs))
    docs = {m: {} for m in assess.METHODS}
    for seed in assess.SEEDS:
        skills = json.loads((ROOT / 'skills' / f'seed-{seed}' / 'final.json').read_text())['docs']
        docs['Skill-S'][str(seed)] = [row['skill'] for row in skills]
        docs['SkillOpt'][str(seed)] = [
            json.loads((ROOT / 'skillopt' / f'seed-{seed}' / f'chain-{slot}' / 'final.json').read_text())['skill']
            for slot in range(3)]
    path = ROOT / 'final-documents.json'
    assess.write(path, docs)
    assess.lock(path)
    assess.run(3)
    print('Confirmed', ROOT / 'confirmation' / 'results.json', flush=True)


if __name__ == '__main__':
    main()
