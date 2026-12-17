"""Source-only heuristic design and scoring for Microsoft's native SkillOpt trainer."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
from math import dist, isfinite
from pathlib import Path
import re
from statistics import fmean
import sys

# The experiment launcher registers the reference checkout for native SkillOpt.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'smoke_compare'))
from skillopt.envs.base import EnvAdapter
from skill_search import _design, _digest, _immutable, _worker
from skill_s.experiment import save


TRAIN_REPLICAS = (2, 3, 3)
SPLIT_SIZES = {'design': 16, 'selection': 32}
RATIO_BOUND = 101


@dataclass(frozen=True)
class RoutingBatch:
    split: str
    size: int
    seed: int

    def __len__(self):
        return self.size


def _soft(gap):
    if gap is None:
        return 0.0
    ratio = 1 + gap / 100
    if not isfinite(ratio) or not 0 < ratio < RATIO_BOUND:
        raise ValueError(f'Unexpected objective/reference ratio {ratio!r}')
    return 1 - ratio / RATIO_BOUND


def _best_trial(result):
    trials = result['design_trials']
    eligible = [i for i, trial in enumerate(trials) if trial['loss'] is not None]
    winner = min(eligible, key=lambda i: trials[i]['loss']) if eligible else None
    source = None if winner is None else trials[winner]['source']
    if source != result['source'] or len(trials) != 3:
        raise ValueError('Unexpected inner-search trial history')
    return winner


def _show_gap(gap):
    return 'invalid' if gap is None else f'{gap:+.2f}%'


def _excerpt(source, limit=500):
    if len(source) <= limit:
        return source
    return source[:180] + '\n[excerpt omitted]\n' + source[-(limit-180):]


def _conversation(runs, winners, index):
    """Compact, auditable content for the upstream mini-batch reflection prompt."""
    steps = []
    for rep, (run, winner) in enumerate(zip(runs, winners, strict=True)):
        trials = run['design_trials']
        per_case = ', '.join(_show_gap(t['gaps'][index]) for t in trials)
        means = ', '.join(_show_gap(t['loss']) for t in trials)
        action = f'Independent search {rep+1}. Wrote three drafts in order.'
        feedback = (f'Draft gaps on this case: {per_case}. Mean gaps across design cases: '
                    f'{means}. Lower is better. ')
        if winner is None:
            feedback += 'No draft was valid on all design cases. ' + str(trials[-1]['feedback'])[:160]
        else:
            feedback += f'Retained draft {winner+1} using the mean across design cases.'
            # Cycle which search supplies the code example. The raw logs retain every draft.
            if rep == index % len(runs):
                action += '\nRetained code excerpt:\n' + _excerpt(run['source'])
        steps.append({'step': rep+1, 'action': action, 'env_feedback': feedback})
    return steps


class RoutingAdapter(EnvAdapter):
    def __init__(self, directory, client, data, refs, families, seed, execute=None):
        self.directory = Path(directory).resolve()
        self.client = client
        self.seed = seed
        self.families = (families,) if isinstance(families, str) else tuple(families)
        if (not self.families or len(self.families) != len(set(self.families))
                or not set(self.families) <= {'tsp', 'cvrp'}):
            raise ValueError('The routing benchmark accepts TSP, CVRP, or both.')
        self.execute = _worker if execute is None else execute
        self.data = {s: {f: data[s][f] for f in self.families} for s in SPLIT_SIZES}
        self.refs = {s: {f: refs[s][f] for f in self.families} for s in SPLIT_SIZES}
        seen_seeds = set()
        for split, count in SPLIT_SIZES.items():
            for family in self.families:
                cases, reference = self.data[split][family], self.refs[split][family]
                if len(cases) != count or len(reference) != count:
                    raise ValueError(f'Expected {count} ordered {family} cases in {split}')
                for case, ref in zip(cases, reference, strict=True):
                    if case['family'] != family or case['seed'] in seen_seeds:
                        raise ValueError('Routing instance family mismatch or repeated seed')
                    seen_seeds.add(case['seed'])
                    coords = case['coordinates']
                    diameter = max(dist(p, q) for p in coords for q in coords)
                    # At most two legs per customer even when every route visits one customer.
                    legs = len(coords) if family == 'tsp' else 2*(len(coords)-1)
                    if not isfinite(ref) or ref <= 0 or legs*diameter/ref >= RATIO_BOUND:
                        raise ValueError('Unable to verify affine score range on source instance')
        self.input_digest = _digest([self.data, self.refs])

    def setup(self, cfg):
        super().setup(cfg)
        self.analyst_workers = cfg.get('analyst_workers', 1)
        self.failure_only = cfg.get('failure_only', False)
        self.minibatch_size = cfg.get('minibatch_size', 8)
        self.edit_budget = cfg.get('edit_budget', 4)

    def get_task_types(self):
        return list(self.families)

    def build_train_env(self, batch_size, seed, **kwargs):
        return self._batch('design', batch_size, seed)

    def build_eval_env(self, env_num, split, seed, **kwargs):
        if split != 'valid_seen':
            raise ValueError(f'Unexpected native selection split {split!r}')
        return self._batch('selection', env_num, seed)

    def _batch(self, split, size, seed):
        expected = SPLIT_SIZES[split] * len(self.families)
        if size != expected:
            raise ValueError(f'SkillOpt requested {size} cases for {split}, expected {expected}')
        return RoutingBatch(split, expected, seed)

    def rollout(self, env_manager, skill_content, out_dir, **kwargs):
        split = env_manager.split
        out = Path(out_dir).resolve()
        if not out.is_relative_to(self.directory):
            raise ValueError('Native rollout output must be inside this training run')
        training = split == 'design'
        if training:
            match = re.fullmatch(r'step_(\d+)', out.parent.name)
            if out.name != 'rollout' or not match or not 1 <= int(match[1]) <= len(TRAIN_REPLICAS):
                raise ValueError('Unexpected native training rollout path or step')
            count = TRAIN_REPLICAS[int(match[1])-1]
        elif split == 'selection' and out.name in {'selection_eval_baseline', 'selection_eval'}:
            count = 1
        else:
            raise ValueError('Unexpected native scoring split or rollout path')
        out.mkdir(exist_ok=True, parents=True)
        _immutable(out/'routing-inputs.json', {
            'schema': 1, 'skill_sha256': sha256(skill_content.encode()).hexdigest(),
            'source_inputs_sha256': self.input_digest, 'families': list(self.families),
            'split': split, 'replicas_per_family': count, 'drafts_per_replica': 3,
            'run_seed': self.seed, 'native_batch_seed': env_manager.seed,
        })

        def trajectory(job):
            family, rep = job
            return _design(out/'trajectories'/family/f'replica-{rep}', skill_content,
                           family, self.data['design'][family], self.refs['design'][family],
                           None if training else self.data[split][family],
                           None if training else self.refs[split][family], self.client, self.execute)

        jobs = [(family, rep) for family in self.families for rep in range(count)]
        with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as pool:
            records = dict(zip(jobs, pool.map(trajectory, jobs), strict=True))
        rows = []
        for family in self.families:
            runs = [records[family, r] for r in range(count)]
            winners = [_best_trial(run) for run in runs]
            for index, case in enumerate(self.data[split][family]):
                case_id = f'{family}-{index:02d}'
                if training:
                    gaps = [None if w is None else run['design_trials'][w]['gaps'][index]
                            for w, run in zip(winners, runs, strict=True)]
                    pred = out/'predictions'/case_id
                    pred.mkdir(exist_ok=True, parents=True)
                    save(pred/'conversation.json', _conversation(runs, winners, index))
                else:
                    gaps = [run['selection_gaps'][index] for run in runs]
                soft = fmean(_soft(gap) for gap in gaps)
                hard = int(all(gap is not None for gap in gaps) and fmean(gaps) < 0)
                rows.append({
                    'id': case_id, 'task_type': family, 'task_description':
                        f'Minimize closed route length on {family.upper()} with '
                        f'{len(case["coordinates"])} locations including the depot. '
                        'The reference uses nearest feasible customer.',
                    'hard': hard, 'soft': soft, 'n_turns': 3*count,
                    'retained_draft_per_replica': [None if w is None else w+1 for w in winners],
                    'case_seed': case['seed'], 'reference_cost': self.refs[split][family][index],
                    'gap_percent_per_replica': gaps,
                    'fail_reason': '' if hard else 'Retained designs did not beat the reference on average or a design was invalid.',
                })
        save(out/'routing-results.json', rows)
        return rows
