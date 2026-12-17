"""Run the predeclared 24+12 budget comparison on the same confirmation protocol."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import subprocess
import sys
import time

import assess

ROOT = Path(__file__).resolve().parent


def fit(job):
    method, seed = job
    if method == 'skills':
        # First 24 completed positions are immutable in this checkpoint.
        def ready():
            file = ROOT/'skills'/f'seed-{seed}'/'state.json'
            return file.exists() and len(json.loads(file.read_text())['history']) >= 24
    else:
        def ready():
            return all((ROOT/'skillopt'/f'seed-{seed}'/f'chain-{i}'/'history.json').exists()
                       for i in range(3))
    while not ready():
        time.sleep(15)
    with (ROOT/'logs'/f'stability-{method}-{seed}.log').open('a') as log:
        subprocess.run([sys.executable, 'stability_arm.py', str(seed), method],
                       check=True, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)


def main():
    methods = {'Skill-S': 'skills', 'SkillOpt': 'skillopt'}
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fit, [(m, s) for s in assess.SEEDS for m in methods.values()]))
    docs = {}
    for label, method in methods.items():
        docs[label] = {}
        for seed in assess.SEEDS:
            bank = json.loads((ROOT/'stability'/method/f'seed-{seed}'/'final.json').read_text())['docs']
            docs[label][str(seed)] = [s['skill'] if isinstance(s, dict) else s for s in bank]
    assess.OUT = ROOT/'stability'/'confirmation'
    path = assess.OUT/'final-documents.json'
    assess.write(path, docs)
    assess.lock(path)
    assess.run(3)
    print('Secondary result ready', assess.OUT/'results.json', flush=True)


if __name__ == '__main__':
    main()
