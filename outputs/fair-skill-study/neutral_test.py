"""Offline end-to-end fixtures for the prospective readout. All writes are temporary.

Uses the real two-draft evaluator, CS/LS trainer, native adapter, document locks
and readout. Replaces the model gateway, executable scoring and upstream optimizer.
The synthetic scores below are unit-test inputs only.
"""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import neutral_compare as cmp
import neutral_control as control
import neutral_harness as harness
import neutral_train as skills
import native_baseline as native

shared = harness.shared


class FixtureTrainer:
    """Minimal upstream-compatible export, with one accepted change per native chain."""
    def __init__(self, cfg, adapter):
        self.cfg, self.a = cfg, adapter

    def train(self):
        a = self.a
        out = Path(self.cfg['out_root'])
        text = Path(self.cfg['skill_init']).read_text()
        env = a.build_eval_env(36, 'valid_seen', a.seed)
        a.rollout(env, text, out / 'initial' / 'eval')
        step = out / 'steps' / 'step_0001'
        a.rollout(a.build_train_env(20, a.seed), text, step / 'train')
        new, _ = a.chat([dict(role='system', content='system'), dict(role='user', content='edit')],
                        600, 1, 'analyst', role='optimizer')
        a.rollout(env, new, step / 'eval')
        (step / 'candidate_skill.md').write_text(new)
        (out / 'best_skill.md').write_text(new)
        cmp.write(out / 'history.json', [dict(action='accept')] + [dict(action='reject')] * 7)
        for epoch in (2, 3, 4):
            cmp.write(out / 'slow_update' / f'epoch_{epoch:02d}' / 'slow_result.json', dict(action='skip'))


class NeutralTest(unittest.TestCase):
    def model_reply(self, payload, path, role, arm):
        tag = path.relative_to(self.root / 'calls').with_suffix('').as_posix()
        self.assertNotIn(tag, self.requests)
        self.requests[tag] = payload['seed']
        prefix, seed, *parts = tag.split('/')
        if role == 'operator':
            if prefix == harness.NATIVE:
                text = 'native ' + parts[0]
            else:
                self.assertEqual(prefix, cmp.SKILLS)
                index = int(parts[0][1:])
                # The last seed in each block should give identical sets.
                if index == 4 or (seed.endswith('3') and index >= 16):
                    text = 'invalid proposal'
                else:
                    text = json.dumps(dict(reason='Compare a test rule.', weight='1', next='d[pos][k]',
                                           pack='tight', away='d[current][k]', note=f'Fixture {index}.'))
        else:
            self.assertEqual(role, 'heuristic')
            slot = int(parts[0]) if prefix == cmp.READOUT else None
            family = parts[-2]
            fi = cmp.FAMILIES.index(family)
            prompt = payload['messages'][-1]['content'].split('Fixed skill:\n')[1].split('\nPrior program:')[0]
            # Three initial specialists, two individually strong generalists and
            # one stronger specialist. Only the latter helps the team.
            if prompt in self.docs:
                score = 18 if fi == self.docs.index(prompt) else 0
            elif prompt.startswith('native '):
                score = 15
            elif 'Fixture 16.' in prompt:
                score = 10
            elif 'Fixture 17.' in prompt:
                score = 8
            elif 'Fixture 18.' in prompt:
                score = 33 if fi == 0 else 0
            else:
                score = -3
            if prefix == cmp.SKILLS and parts[0] == 's04':
                # A failed proposal reuses an existing text. Even a lucky replay
                # must never replace that text's earlier scores.
                score = 80
            if prefix == cmp.READOUT:
                # Draw-wise maxima would spuriously increase the set average.
                score += (int(parts[1]) - 2) * (12 if slot == 1 else -12)
                # Hash of the text is absent in this key. All arms must get
                # the same model seed for a matched draw, family and draft.
                key = (seed, slot, parts[1], family, parts[-1])
                self.assertEqual(self.paired.setdefault(key, payload['seed']), payload['seed'])
            text = str(score)
        return {'choices': [{'message': {'content': text}}]}

    @staticmethod
    def score_training(source, split, family):
        return dict(scores=[float(source)] * shared.COUNTS[split], raw=[])

    @staticmethod
    def score_testing(source, batch):
        return [dict(cost=shared.evaluation.reference_cost(c) / (1 + float(source)/100)) for c in batch]

    def test_protocol(self):
        self.docs = skills.initial()
        self.requests, self.paired = {}, {}
        actual_make = cmp.make_panel
        with contextlib.ExitStack() as stack:
            self.root = Path(stack.enter_context(TemporaryDirectory())).resolve() / 'study'
            (self.root / 'locks').mkdir(parents=True)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            for mod in (cmp, shared, skills):
                stack.enter_context(patch.object(mod, 'ROOT', self.root))
            stack.enter_context(patch.object(control, 'OUT', self.root / 'neutral-native'))
            stack.enter_context(patch.object(native, 'ReflACTTrainer', FixtureTrainer))
            stack.enter_context(patch.object(cmp, 'make_panel',
                                side_effect=lambda b, panel_key: actual_make(b, panel_key='fixture/' + panel_key)))
            stack.enter_context(patch.object(shared, 'execute', side_effect=self.score_testing))
            stack.enter_context(patch.object(shared, 'scored', side_effect=self.score_training))
            stack.enter_context(patch.object(shared, 'network_slot', contextlib.nullcontext))
            gateway = stack.enter_context(patch.object(shared, 'gateway'))
            gateway.return_value.request.side_effect = self.model_reply
            start = self.root / 'start.json'
            cmp.write(start, self.docs)
            for cohort in cmp.COHORTS:
                control.prepare(cohort, start)
                stage = cmp.stage_for(cohort)
                cmp.run(stage, 'prepare')
                self.assertRaises(FileNotFoundError, cmp.run, stage, 'score')
            self.assertFalse(self.requests)
            for cohort in cmp.COHORTS:
                stage = cmp.stage_for(cohort)
                for seed in stage.seeds:
                    # Alternate who requests the initial implementations first.
                    if seed % 2:
                        skills.run(seed)
                    for slot, text in enumerate(self.docs):
                        out = control.OUT / f'seed-{seed}' / f'chain-{slot}'
                        out.mkdir(parents=True)
                        native.run(harness, seed, slot, text, out)
                    if not seed % 2:
                        skills.run(seed)
                    state = cmp.read(self.root / 'neutral-skills' / f'seed-{seed}' / 'state.json')
                    self.assertEqual(len(state['history']), 36)
                    self.assertEqual(state['members'][3]['skill'], self.docs[0])
                    self.assertEqual(state['members'][3]['individual'], 80)
                    self.assertEqual(state['rounds'][1]['retained'], ['s01', 's02', 's03'])
                    self.assertEqual(sum(k.startswith(f'{harness.COMMON}/{seed}/') for k in self.requests), 18)
                    selected = cmp.skills_texts(seed, self.docs)
                    top = cmp.individual_top_three(seed, selected)
                    if seed % 100 == 3:
                        self.assertEqual(selected, self.docs)
                        self.assertEqual(top, selected)
                    else:
                        self.assertEqual(selected[:2], self.docs[1:])
                        self.assertIn('Fixture 18.', selected[2])
                        self.assertEqual(top[2], selected[2])
                        self.assertIn('Fixture 16.', top[0])
                        self.assertIn('Fixture 17.', top[1])
                result = cmp.run(stage, 'score')
                seen = len(self.requests)
                self.assertEqual(cmp.run(stage, 'report'), result)
                self.assertEqual(cmp.run(stage, 'score'), result)
                self.assertEqual(len(self.requests), seen)
                expected = dict(initial=18, native=15, skills=(23+23+18)/3, individual=(53/3+53/3+18)/3)
                for arm, value in expected.items():
                    self.assertAlmostEqual(result['means'][arm]['set'], value)
                    self.assertAlmostEqual(result['means'][arm]['within_family_gain'], 0)
                self.assertAlmostEqual(result['means']['skills']['gain'], 12)
                self.assertAlmostEqual(result['comparisons']['skills vs individual']['by_seed'][str(cohort+2)], 0)
                self.assertEqual(result['unique_draws'], 2*11*3 + 6*3)
                duplicate = self.root / 'deliberate-duplicate' / 'instances.json'
                cmp.write(duplicate, [dict(cmp.read(stage.out / 'instances.json')[0], id='other label')])
                self.assertRaises(ValueError, cmp.run, stage, 'prepare')
                cmp.write(duplicate, [])
                bad = self.root / 'neutral-skills' / f'seed-{cohort}' / 'final.json'
                altered = cmp.read(bad)
                altered['docs'][0]['skill'] = 'changed'
                cmp.write(bad, altered)
                self.assertRaises(ValueError, cmp.run, stage, 'score')
                self.assertEqual(len(self.requests), seen)
            self.assertEqual(len(self.paired), 6*3*3*3*2)


if __name__ == '__main__':
    unittest.main()
