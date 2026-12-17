"""Compare the WikiSkill-inspired proposer with the native baseline on frozen texts."""
from concurrent.futures import ThreadPoolExecutor
import json
import time

import assess
from run_study import ROOT, train


def main():
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(train, [(f'wiki-{s}', ['wiki_train.py', str(s)]) for s in assess.SEEDS]))
    native_files = {str(s): [ROOT/'skillopt'/f'seed-{s}'/f'chain-{i}'/'final.json' for i in range(3)]
                    for s in assess.SEEDS}
    while not all(p.is_file() for paths in native_files.values() for p in paths):
        time.sleep(20)
    documents = {'Skill-S': {}, 'SkillOpt': {}}
    for seed in assess.SEEDS:
        result = json.loads((ROOT/'wiki'/f'seed-{seed}'/'final.json').read_text())
        documents['Skill-S'][str(seed)] = [r['skill'] for r in result['docs']]
        documents['SkillOpt'][str(seed)] = [json.loads(p.read_text())['skill'] for p in native_files[str(seed)]]
    assess.OUT = ROOT/'wiki'/'confirmation'
    path = assess.OUT/'final-documents.json'
    assess.write(path, documents)
    assess.lock(path)
    assess.run(3)
    print('Wiki-trained Skill-S vs native SkillOpt ready', assess.OUT/'results.json', flush=True)


if __name__ == '__main__':
    main()
