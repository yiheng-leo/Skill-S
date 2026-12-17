"""One independent Microsoft SkillOpt document trained on routing design and selection data."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

from shared import REPO, _digest
from cityu import MODEL, OUTPUT_LIMIT
from skill_s.experiment import locked_run, save
from skillopt_model import native_gateway


SKILLOPT = Path(os.environ.get("SKILLOPT_REPO", REPO / "references" / "SkillOpt")).resolve()
sys.path.insert(0, str(SKILLOPT))
from skillopt.config import flatten_config, load_config
from skillopt.engine import trainer as native


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _text(path, value):
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(value, encoding="utf-8")
    tmp.replace(path)


@contextmanager
def _checkpoints(directory, initial, bridge, adapter):
    """The trainer writes history, active skill and best skill separately; commit them together."""
    checkpoint = directory / "checkpoint.json"
    root = directory / "native"
    root.mkdir(exist_ok=True)
    state_file = root / "runtime_state.json"
    history_file = root / "history.json"
    checked = _read(checkpoint) if checkpoint.exists() else None
    if checked:
        state = checked["state"]
        latest = root / "skills" / f"skill_v{state['last_completed_step']:04d}.md"
        latest.parent.mkdir(exist_ok=True)
        _text(latest, checked["current"])
        best_version = root / "skills" / f"skill_v{state['best_step']:04d}.md"
        _text(best_version, checked["best"])
        _text(root / "best_skill.md", checked["best"])
        save(history_file, checked["history"])
        save(state_file, state)

    def commit(out_root, state):
        step = int(state["last_completed_step"])
        current = (root / "skills" / f"skill_v{step:04d}.md").read_text()
        best = (root / "skills" / f"skill_v{state['best_step']:04d}.md").read_text()
        history = _read(history_file) if step else []
        if [row["step"] for row in history] != list(range(1, step + 1)):
            raise ValueError("Incomplete native training history")
        save(checkpoint, dict(state=state, current=current, best=best, history=history))
        save(state_file, state)
        _text(root / "best_skill.md", best)

    rollout = adapter.rollout

    def observed_rollout(env, skill, out_dir, **kwargs):
        path = Path(out_dir)
        match = re.fullmatch(r"step_(\d+)", path.parent.name)
        bridge.step = int(match[1]) if match else 0
        # Upstream restores selection scores of previous edits on resume, but omits S0.
        # Reuse its independent validation even if a later edit reproduces S0 verbatim.
        if path.name == "selection_eval" and skill == initial:
            baseline = root / "selection_eval_baseline" / "routing-results.json"
            if baseline.exists():
                path.mkdir(exist_ok=True)
                save(path / "selection-cache.json", {"source": str(baseline.relative_to(root))})
                return _read(baseline)
        return rollout(env, skill, out_dir, **kwargs)

    with patch.object(native, "_load_history", lambda _: checked["history"][:] if checked else []), \
         patch.object(native, "_load_runtime_state", lambda _: checked["state"] if checked else None), \
         patch.object(native, "_save_runtime_state", commit), \
         patch.object(native, "_save_history", lambda _, rows: save(history_file, rows)), \
         patch.object(adapter, "rollout", observed_rollout):
        yield


def train_document(directory, client, data, refs, families, seed, starter, *, execute=None):
    """Return the highest-validation SkillOpt document after three native patch updates."""
    from skillopt_adapter import RoutingAdapter

    directory = Path(directory).resolve()
    families = tuple(families)
    if not families or len(set(families)) != len(families) or set(families) - {"tsp", "cvrp"}:
        raise ValueError(f"Invalid training families {families}")
    initial = starter.read_text() if isinstance(starter, Path) else starter
    if not isinstance(initial, str) or not initial.strip():
        raise ValueError("A nonempty starter Markdown document is required")
    splits = ("design", "selection")
    source = {s: {f: data[s][f] for f in families} for s in splits}
    reference = {s: {f: refs[s][f] for f in families} for s in splits}
    for split in splits:
        if any(not source[split][f] or len(source[split][f]) != len(reference[split][f])
               for f in families):
            raise ValueError(f"Invalid source or reference data for {split}")
    design_count = sum(len(cases) for cases in source["design"].values())
    selection_count = sum(len(cases) for cases in source["selection"].values())
    cfg = flatten_config(load_config(str(SKILLOPT / "configs" / "_base_" / "default.yaml")))
    cfg.update(env="routing", seed=seed, skill_init=str(directory / "initial.md"),
               out_root=str(directory / "native"), train_size=design_count,
               batch_size=design_count, sel_env_num=selection_count, num_epochs=3,
               accumulation=1, analyst_workers=1, use_slow_update=False, use_meta_skill=False,
               gate_metric="soft", use_gate=True, eval_test=False,
               model_backend="openai_compatible", optimizer_backend="openai_compatible",
               target_backend="openai_compatible", target_model=MODEL, optimizer_model=MODEL)
    identity = dict(version=1, seed=seed, families=list(families), model=MODEL,
                    initial_digest=_digest(initial), data_digest=_digest([source, reference]),
                    config_digest=_digest(cfg), draft_limit=OUTPUT_LIMIT,
                    train_replicas=[2, 3, 3], validation_replicas=1, drafts_per_trajectory=3)
    with locked_run(directory):
        identity_file = directory / "input-identity.json"
        if identity_file.exists():
            if _read(identity_file) != identity:
                raise ValueError(f"Inputs differ from the registered run in {directory}")
        else:
            save(identity_file, identity)
        _text(directory / "initial.md", initial)
        complete = directory / "training-result.json"
        if complete.exists():
            result = _read(complete)
            best = (directory / "best_skill.md").read_text()
            if _digest(best) != result["best_digest"]:
                raise ValueError("Completed best skill differs from its recorded digest")
            return best

        adapter = RoutingAdapter(directory, client, source, reference, families, seed, execute=execute)
        with native_gateway(directory / "optimizer-calls", client, OUTPUT_LIMIT) as bridge:
            with _checkpoints(directory, initial, bridge, adapter):
                summary = native.ReflACTTrainer(cfg, adapter).train()
        checkpoint = _read(directory / "checkpoint.json")
        if summary["total_steps"] != 3 or checkpoint["state"]["last_completed_step"] != 3:
            raise ValueError("Native SkillOpt returned an incomplete training run")
        best = (directory / "native" / "best_skill.md").read_text()
        if checkpoint["best"] != best:
            raise ValueError("Native best skill differs from the committed best skill")
        _text(directory / "best_skill.md", best)
        # The native selection cache can legitimately skip both model calls and scoring.
        episodes = list((directory / "native").glob("**/trajectories/*/replica-*/result.json"))
        counts = {f: sum(path.parent.parent.name == f for path in episodes) for f in families}
        if any(count > 12 for count in counts.values()):
            raise ValueError("Routing trajectory budget exceeded")
        save(complete, dict(best_digest=_digest(best), best_step=summary["best_step"],
                            validation_reward=checkpoint["state"]["best_score"],
                            actions=[row["action"] for row in checkpoint["history"]],
                            finished_trajectories_by_family=counts,
                            maximum_drafts_per_family=36,
                            observed_validation_rollouts=len(list((directory / "native").glob(
                                "steps/step_*/selection_eval/routing-results.json"))) + 1))
        return best
