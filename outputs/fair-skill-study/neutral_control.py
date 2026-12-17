"""Launch the unchanged native SkillOpt CLI on a locked set of three shared documents.

smoke uses temporary files and test doubles only. prepare freezes inputs offline.
Only run starts real training, with existing model and CPU concurrency limits.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
from pathlib import Path

import neutral_harness as harness

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'neutral-native'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def freeze(path, data):
    if path.exists():
        if read(path) != data:
            raise ValueError(f'Locked inputs changed: {path}')
        return
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


def prepare(cohort, starters):
    seeds = harness.COHORTS[cohort]
    docs = read(starters)
    if (not isinstance(docs, list) or len(docs) != 3
            or not all(isinstance(d, str) and d.strip() for d in docs)
            or len({d.strip() for d in docs}) != 3):
        raise ValueError('Expected a JSON array of three distinct, nonempty strings')
    base = OUT / f'cohort-{cohort}'
    base.mkdir(parents=True, exist_ok=True)
    locked = base / 'starters.json'
    plan = dict(seeds=list(seeds), common=harness.COMMON, native=harness.NATIVE,
                starter_sha256=harness.shared.digest(docs),
                panel_sha256=harness.shared.digest(harness.CASES),
                code_sha256={filename: hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
                             for filename in ('native_baseline.py', 'neutral_harness.py')})
    with (base / '.inputs.lock').open('a') as fp:
        fcntl.flock(fp, fcntl.LOCK_EX)
        for seed in seeds:
            for j, doc in enumerate(docs):
                chain = OUT / f'seed-{seed}' / f'chain-{j}'
                initial = chain / 'initial.md'
                if initial.exists() and initial.read_text() != doc:
                    raise ValueError(f'Existing chain started with a different document: {initial}')
                tag = harness.cache_tag(f'fair-common/{seed}/initial/{j}')
                rec = harness.shared.ROOT / 'records' / (tag + '.json')
                if rec.exists() and read(rec)['signature'] != harness.shared.digest([tag, doc, 'sequential']):
                    raise ValueError(f'Shared evaluation already differs: {rec}')
        freeze(base / 'protocol.json', plan)
        freeze(locked, docs)
    return locked


def jobs(cohort, locked):
    return [(f'neutral-native-{s}-{j}',
             ['native_baseline.py', str(s), str(j), '--harness', 'neutral_harness',
              '--starters', str(locked), '--output', str(OUT)])
            for s in harness.COHORTS[cohort] for j in range(3)]


def smoke():
    """Exercise CLI parsing, native adapter, shared record locks and restart logic offline."""
    import runpy
    import sys
    from tempfile import TemporaryDirectory
    from unittest import TestCase
    from unittest.mock import patch

    import native_baseline  # also adds the native project to the import path
    from skillopt.engine import trainer

    check = TestCase()
    shared = harness.shared

    class FakeTrainer:
        def __init__(self, cfg, adapter):
            self.cfg, self.adapter = cfg, adapter

        def train(self):
            a = self.adapter
            env = a.build_eval_env(36, 'valid_seen', a.seed)
            native = Path(self.cfg['out_root'])
            text = Path(self.cfg['skill_init']).read_text()
            check.assertEqual(len(a.rollout(env, text, native / 'initial' / 'eval')), 36)
            text += ' revised'
            step = native / 'steps' / 'step_0001'
            a.rollout(env, text, step / 'eval')
            a.chat([dict(role='system', content='system'), dict(role='user', content='prompt')],
                   600, 1, 'analyst', role='optimizer')
            (step / 'candidate_skill.md').write_text(text)
            (native / 'best_skill.md').write_text(text)
            native_baseline.save(native / 'history.json', [dict(action='accept')] + [dict(action='reject')] * 7)
            for epoch in (2, 3, 4):
                native_baseline.save(native / 'slow_update' / f'epoch_{epoch:02d}' / 'slow_result.json',
                                     dict(action='skip'))

    def fake_score(source, split, family):
        return dict(scores=[1.] * shared.COUNTS[split], raw=[])

    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / 'locks').mkdir()
        starters = root / 'input.json'
        docs = ['A', 'B', 'C']
        starters.write_text(json.dumps(docs))
        with (patch.dict(globals(), OUT=root / 'neutral-native'),
              patch.object(shared, 'ROOT', root),
              patch.object(shared, 'gateway', side_effect=AssertionError('Offline only')),
              patch.object(shared, 'llm', return_value='mock') as llm,
              patch.object(shared, 'scored', side_effect=fake_score),
              patch.object(trainer, 'ReflACTTrainer', FakeTrainer)):
            for cohort in harness.COHORTS:
                locked = prepare(cohort, starters)
                schedule = jobs(cohort, locked)
                check.assertEqual(len(schedule), 9)
                args = schedule[-1][1]
                seed, slot = int(args[1]), int(args[2])
                check.assertEqual((seed, slot), (cohort + 2, 2))
                common = f'fair-neutral-common/{seed}/initial/{slot}'
                native = f'fair-neutral-native/{seed}/chain-{slot}'
                shared.evaluate(common, docs[slot])  # other arm got there first
                with patch.object(sys, 'argv', args):
                    runpy.run_path(str(ROOT / args[0]), run_name='__main__')
                    runpy.run_path(str(ROOT / args[0]), run_name='__main__')
                calls = [c.args[0] for c in llm.call_args_list]
                check.assertEqual(len(calls), 13)
                check.assertEqual(sum(t.startswith(common + '/inner/') for t in calls), 6)
                check.assertEqual(sum(t.startswith(native + '/fast-1/inner/') for t in calls), 6)
                check.assertTrue(calls[-1].startswith(native + '/optimizer/fast-1/analyst-'))
                check.assertEqual(llm.call_args.kwargs, dict(system='system', max_tokens=600, temperature=0.3))
                chain = OUT / f'seed-{seed}' / 'chain-2'
                check.assertTrue((chain / '.train.lock').exists())
                check.assertEqual(read(chain / 'final.json')['cache_tag'], native + '/fast-1')
                check.assertEqual(read(root / 'records' / (common + '.json'))['tag'], common)
                check.assertEqual(prepare(cohort, starters), locked)
                check.assertRaises(ValueError, harness.evaluate, f'fair-common/{seed}/initial/2', 'changed')
                starters.write_text(json.dumps(['changed', 'B', 'C']))
                check.assertRaises(ValueError, prepare, cohort, starters)
                starters.write_text(json.dumps(docs))
                llm.reset_mock()
            for bad in ('fair-common/101/initial/0', 'fair-skillopt/301/chain-3/fast-1',
                        'fair-skills/301/initial/0', 'fair-common/401/initial/../2'):
                check.assertRaises(ValueError, harness.cache_tag, bad)
    print('Offline smoke passed for both cohorts. No model calls or training outputs.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('smoke')
    for name in ('prepare', 'run'):
        p = commands.add_parser(name)
        p.add_argument('--cohort', type=int, choices=harness.COHORTS, required=True)
        p.add_argument('--starters', type=Path, required=True)
        if name == 'run':
            p.add_argument('--workers', type=int, choices=(1, 2, 3, 4), default=3)
    args = parser.parse_args()
    if args.command == 'smoke':
        return smoke()
    locked = prepare(args.cohort, args.starters)
    print(f'Locked shared documents at {locked}', flush=True)
    if args.command == 'run':
        from run_study import train
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(train, jobs(args.cohort, locked)))


if __name__ == '__main__':
    main()
