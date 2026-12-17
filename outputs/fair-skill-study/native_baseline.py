"""Run a native SkillOpt chain with full traces from the shared heuristic evaluator."""
import argparse
import fcntl
import hashlib
import importlib
import json
import random
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
UPSTREAM = Path(__file__).resolve().parents[2] / 'third_party/SkillOpt'
sys.path.insert(0, str(UPSTREAM))
from skillopt.config import flatten_config, load_config
from skillopt.datasets.base import BaseDataLoader, BatchSpec
from skillopt.engine.trainer import ReflACTTrainer
from skillopt.envs.base import EnvAdapter
from skillopt.model import openai_compatible_backend as backend
from skillopt.optimizer.slow_update import inject_empty_slow_update_field


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False))
    temp.replace(path)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class PanelLoader(BaseDataLoader):
    """Two disjoint batches of 40 out of a design panel of 84 in every epoch."""
    def __init__(self, harness):
        self.harness = harness
        assert len(harness.CASES['design']) == 84
        assert len(harness.CASES['selection']) == 36
        for split in ('design', 'selection'):
            assert all(c['family'] == harness.FAMILIES[i % 3]
                       for i, c in enumerate(harness.CASES[split]))

    def plan_train_epoch(self, *, epoch, steps_per_epoch, accumulation, batch_size, seed, **kwargs):
        assert (steps_per_epoch, accumulation, batch_size) == (2, 1, 40)
        order = random.Random(seed).sample(range(28), 28)
        # Start four indices later each epoch, so the four absent design rows rotate.
        interleaved = [3 * j + k for j in order for k in range(3)]
        offset = 4 * (epoch - 1)
        pool = (interleaved[offset:] + interleaved[:offset])[:80]
        batches = []
        for pos, batch_seed in enumerate(self.make_base_seeds(2, 1, seed)):
            indices = pool[40 * pos:40 * (pos + 1)]
            batches.append(BatchSpec('train', 'design', batch_seed, 40, indices))
        random.Random(seed + epoch * 1000).shuffle(batches)
        return batches

    def build_train_batch(self, batch_size, seed, **kwargs):
        assert batch_size == 20
        indices = random.Random(seed).sample(range(84), 20)
        return BatchSpec('train', 'design', seed, 20, indices)

    def build_eval_batch(self, env_num, split, seed, **kwargs):
        assert split == 'valid_seen' and env_num == 36
        return BatchSpec('eval', 'selection', seed, 36, list(range(36)))


class ProviderFailure(BaseException):
    """Stop on unrecoverable transport failure even if upstream catches Exception."""


class RoutingAndPacking(EnvAdapter):
    def __init__(self, harness, seed, slot, folder):
        self.harness = harness
        self.seed = seed
        self.slot = slot
        self.folder = folder
        self.step = 'initial'
        self.loader = PanelLoader(harness)

    def setup(self, cfg):
        super().setup(cfg)
        self.analyst_workers = 1
        self.failure_only = False
        self.minibatch_size = cfg['minibatch_size']
        self.edit_budget = cfg['edit_budget']

    def get_dataloader(self):
        return self.loader

    def get_task_types(self):
        return list(self.harness.FAMILIES)

    def build_env_from_batch(self, batch, **kwargs):
        cases = self.harness.CASES[batch.split]
        return [dict(index=i, id=cases[i]['id'], task_type=cases[i]['family'],
                     task_description=f"Design a reusable feasible {cases[i]['family']} heuristic. Instance distribution: {cases[i]['group']}.",
                     split=batch.split) for i in batch.payload]

    def build_train_env(self, batch_size, seed, **kwargs):
        return self.build_env_from_batch(self.loader.build_train_batch(batch_size, seed))

    def build_eval_env(self, env_num, split, seed, **kwargs):
        return self.build_env_from_batch(self.loader.build_eval_batch(env_num, split, seed))

    def lookup(self, skill):
        members = self.folder / 'members'
        path = members / (digest(skill) + '.json')
        if path.exists():
            return read(path)
        # Epoch 1 can append an empty protected block to an unchanged document.
        for path in members.glob('*.json'):
            rec = read(path)
            if inject_empty_slow_update_field(rec['skill']) == skill:
                return rec
        return None

    def rollout(self, env, skill, out_dir, **kwargs):
        out = Path(out_dir)
        name = out.parent.name
        if name.startswith('step_'):
            self.step = 'fast-' + str(int(name[5:]))
        elif name.startswith('epoch_'):
            self.step = 'slow-' + str(int(name[6:]))
        split = env[0]['split']
        rec = self.lookup(skill)
        if rec is None:
            if split != 'selection':
                raise RuntimeError(f'Missing selection record for design reflection in {out}')
            tag = (f'fair-common/{self.seed}/initial/{self.slot}' if self.step == 'initial'
                   else f'fair-skillopt/{self.seed}/chain-{self.slot}/{self.step}')
            rec = self.harness.evaluate(tag, skill, mode='sequential')
            if rec['skill'] != skill or rec['tag'] != tag:
                raise RuntimeError('Shared evaluator returned the wrong candidate')
            save(self.folder/'members'/(digest(skill) + '.json'), rec)
        result = []
        for item in env:
            i = item['index']
            family = item['task_type']
            value = rec[split][i]
            soft = (value + 100) / 10000
            if not 0 <= soft <= 1:
                raise ValueError(f'Score outside affine gate range: {value}')
            trials = rec['trials'][family]
            row = dict(id=item['id'], task_type=family, task_description=item['task_description'],
                       hard=int(value > 0), soft=soft, n_turns=len(trials))
            if value <= 0:
                row['fail_reason'] = 'Invalid heuristic.' if value == -100 else 'Matched or underperformed the reference heuristic.'
            result.append(row)
            if split == 'design':
                trace = []
                for trial in trials:
                    score = trial['design'][i // 3]
                    feedback = f'Draft score on this instance {score:+.4f}. Zero matches the reference. Higher is better.'
                    if score == -100 and trial.get('error'):
                        feedback += ' Example evaluation error from this draft on the design panel: ' + trial['error']
                    if trial['iteration'] == rec['selected'][family]:
                        feedback += ' The shared evaluator retained this draft on the whole design panel.'
                    trace.append(dict(step=trial['iteration'], action=trial['source'], env_feedback=feedback))
                save(out/'predictions'/item['id']/'conversation.json', trace)
        save(out/'adapter-results.json', result)
        return result

    def chat(self, messages, max_completion_tokens, retries, stage, *, role, **kwargs):
        assert [m['role'] for m in messages] == ['system', 'user'] and role == 'optimizer'
        sig = digest(json.dumps(messages, sort_keys=True))
        tag = f'fair-skillopt/{self.seed}/chain-{self.slot}/optimizer/{self.step}/{stage}-{sig}'
        try:
            response = self.harness.llm(tag, messages[1]['content'], system=messages[0]['content'],
                                        max_tokens=min(max_completion_tokens, 8000), temperature=0.3)
        except (RuntimeError, OSError) as exc:
            raise ProviderFailure(f'Provider interrupted {tag}. Resume the chain.') from exc
        # The shared gateway records billed usage for both methods.
        return response, dict(prompt_tokens=0, completion_tokens=0, total_tokens=0)


def run(harness, seed, slot, starter, folder):
    if (folder/'final.json').exists():
        return
    adapter = RoutingAndPacking(harness, seed, slot, folder)
    initial = folder/'initial.md'
    if initial.exists() and initial.read_text() != starter:
        raise ValueError('Starter changed after this chain started')
    initial.write_text(starter)
    native = folder/'native'
    cfg = flatten_config(load_config(str(UPSTREAM/'configs/_base_/default.yaml')))
    cfg.update(env='constructive', out_root=str(native), skill_init=str(initial), seed=10*seed+slot,
               train_size=80, batch_size=40, num_epochs=4, accumulation=1, sel_env_num=36,
               analyst_workers=1, eval_test=False, use_gate=True, gate_metric='soft',
               use_meta_skill=True, use_slow_update=True, slow_update_samples=20,
               slow_update_gate_with_selection=True, optimizer_model='CS/DeepSeek-V4-Flash-FP8',
               target_model='CS/DeepSeek-V4-Flash-FP8', optimizer_backend='openai_compatible',
               target_backend='openai_compatible', model_backend='openai_compatible')
    save(folder/'config.json', cfg)
    with patch.object(backend, '_chat_messages_impl', adapter.chat):
        ReflACTTrainer(cfg, adapter).train()

    history = read(native/'history.json')
    assert len(history) == 8
    rows = []
    current = adapter.lookup(starter)
    def append(stage, action, path=None):
        nonlocal current
        proposed = adapter.lookup(path.read_text()) if path is not None and path.exists() else None
        if action.startswith('accept'):
            if proposed is None:
                raise RuntimeError(f'Missing accepted candidate in {stage}')
            current = proposed
        rows.append(dict(stage=stage, slot=slot, action=action, proposed_tag=proposed and proposed['tag'],
                         tag=current['tag'], skill=current['skill'], selection=current['selection']))
    append('initial', 'initial')
    for i, step in enumerate(history, 1):
        append(f'fast-{i}', step['action'], native/'steps'/f'step_{i:04d}'/'candidate_skill.md')
        if i in (4, 6, 8):
            slow = native/'slow_update'/f'epoch_{i//2:02d}'
            action = read(slow/'slow_result.json').get('action', 'skip')
            append(f'slow-{i//2}', action, slow/'candidate_skill.md')
    assert len(rows) == 12
    # Deploy the text exported by upstream, including any protected field.
    best_skill = (native/'best_skill.md').read_text()
    best = adapter.lookup(best_skill)
    if best is None:
        raise RuntimeError('Missing record for native best_skill.md')
    save(folder/'history.json', rows)
    save(folder/'final.json', dict(best, skill=best_skill))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seed', type=int)
    parser.add_argument('slot', type=int, choices=range(3))
    parser.add_argument('--harness', default='fair_shared')
    parser.add_argument('--starters', type=Path, default=ROOT/'starters.json')
    parser.add_argument('--output', type=Path, default=ROOT/'skillopt')
    args = parser.parse_args()
    directory = args.output/f'seed-{args.seed}'/f'chain-{args.slot}'
    directory.mkdir(parents=True, exist_ok=True)
    with (directory/'.train.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(importlib.import_module(args.harness), args.seed, args.slot, read(args.starters)[args.slot], directory)
