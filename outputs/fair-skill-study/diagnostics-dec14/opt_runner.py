"""SkillOpt adapter for one independent chain. Importing this file makes no calls.

Use the Skill-S venv, one process per chain. Pass fair_shared or a compatible
harness. For independent starts call run three times with the same text, slots
0..2 and distinct folders. A single full-budget chain uses slot 0 and 3x the
epochs in a fresh folder. Each chain spends 3 * epochs evaluation opportunities.

The harness owns the model, evaluator, cache and token ledger. Change its run_key
when changing the evaluator or seed mapping. To share starter draws, remap the
/initial request in the harness and return that record with the requested tag
and cache_tag set to the real shared key. Charge shared draws to each method.
"""
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sys
from threading import Lock
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import confirm_native as pinned
import native_baseline as native

_trainer_lock = Lock()  # Upstream config and the patched chat entrypoint are process-global.


def _guard():
    pinned.disk_guard()
    if (HERE / "STOP").exists():
        raise SystemExit("diagnostics-dec14 STOP")


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


def _config(folder, seed, slot, epochs, model):
    cfg = native.flatten_config(native.load_config(str(native.UPSTREAM / "configs/_base_/default.yaml")))
    # The upstream trainer serializes its entire config. All chat goes via the harness.
    for k in cfg:
        if "api_key" in k or "password" in k or "secret" in k:
            cfg[k] = ""
    cfg.update(env="constructive", out_root=str(folder / "native"),
               skill_init=str(folder / "initial.md"), seed=10 * seed + slot,
               train_size=80, batch_size=40, accumulation=1, num_epochs=epochs,
               analyst_workers=1, eval_test=False, sel_env_num=36, use_gate=True,
               gate_metric="soft", use_slow_update=True, use_meta_skill=True,
               slow_update_samples=20, slow_update_gate_with_selection=True,
               optimizer_model=model, target_model=model, model_backend="openai_compatible",
               optimizer_backend="openai_compatible", target_backend="openai_compatible")
    return cfg


class _Bridge:
    """Route legacy adapter tags to the isolated, auditable namespace for this pilot."""
    def __init__(self, harness, meta):
        self.harness = harness
        self.FAMILIES, self.CASES = getattr(harness, "FAMILIES", ("tsp", "cvrp", "bp")), harness.CASES
        seed, slot = meta["seed"], meta["slot"]
        self.start = f"fair-common/{seed}/initial/{slot}"
        self.old = f"fair-skillopt/{seed}/chain-{slot}/"
        self.prefix, self.epochs = meta["prefix"], meta["epochs"]
        self.starter_sha = meta["starter_sha"]

    def _key(self, tag, operator=False):
        if not operator and tag == self.start:
            return self.prefix + "initial"
        if not tag.startswith(self.old):
            raise ValueError("Unexpected SkillOpt chain")
        suffix = tag[len(self.old):]
        parts = suffix.split("/")
        if operator:
            if (len(parts) != 3 or parts[0] != "optimizer"
                    or not re.fullmatch(r"[a-z_]+-[a-f0-9]{64}", parts[2])):
                raise ValueError("Unexpected optimizer tag")
            stage = parts[1]
        elif len(parts) == 1:
            stage = parts[0]
        else:
            raise ValueError("Unexpected candidate tag")
        match = re.fullmatch(r"(fast|slow)-([1-9][0-9]*)", stage)
        if not match:
            raise ValueError("Invalid update stage")
        i = int(match[2])
        if not ((1 <= i <= 2 * self.epochs) if match[1] == "fast" else (2 <= i <= self.epochs)):
            raise ValueError("Outside planned budget")
        return self.prefix + suffix

    def evaluate(self, tag, skill, mode="sequential"):
        _guard()
        key = self._key(tag)
        if mode != "sequential" or (tag == self.start and native.digest(skill) != self.starter_sha):
            raise ValueError("Unexpected evaluation mode or starter")
        try:
            rec = self.harness.evaluate(key, skill)
            if (rec["tag"], rec["skill"]) != (key, skill):
                raise ValueError("Evaluator returned an unrelated record")
            if len(rec["design"]) != 84 or len(rec["selection"]) != 36:
                raise ValueError("Invalid evaluation panel")
        except Exception as exc:
            raise native.ProviderFailure(f"Interrupted evaluation at {key}") from exc
        return dict(rec, tag=tag, cache_tag=rec.get("cache_tag", key))

    def llm(self, tag, prompt, *, system, max_tokens, temperature):
        _guard()
        try:
            key = self._key(tag, operator=True)
            return self.harness.llm(key, prompt, system=system, max_tokens=max_tokens,
                                    temperature=temperature)
        except Exception as exc:
            # Upstream catches ordinary exceptions and can skip an update.
            raise native.ProviderFailure(f"Interrupted optimizer at {tag}") from exc


class _Loader(native.PanelLoader):
    def plan_train_epoch(self, *, epoch, **kw):
        self.epoch = epoch
        # The old four-epoch loader shifts by four rows per epoch. Cycle the
        # offset after the full 84 rows for uninterrupted runs over 21 epochs.
        return super().plan_train_epoch(epoch=1 + (epoch - 1) % 21, **kw)


class _Adapter(native.RoutingAndPacking):
    def chat(self, messages, max_completion_tokens, retries, stage, **kw):
        # Resuming after a slow update can bypass rollout(), which normally
        # assigns self.step before the meta request.
        if stage in pinned.LONG_ROLES:
            self.step = f"slow-{self.loader.epoch}"
        return super().chat(messages, max_completion_tokens, retries, stage, **kw)


def _readout(adapter, starter, folder, epochs):
    """Read every opportunity, including rejected proposals and cache hits."""
    path = folder / "native"
    steps = native.read(path / "history.json")
    if len(steps) != epochs * 2:
        raise ValueError("Incomplete native training history")
    rows, seen = [], set()
    active = adapter.lookup(starter)

    def log(stage, action, candidate):
        nonlocal active
        if action.startswith("accept"):
            if candidate is None:
                raise ValueError("Missing accepted candidate")
            active = candidate
        key = candidate and candidate["cache_tag"]
        rows.append(dict(stage=stage, action=action, proposed_tag=key, reused=key in seen,
                         tag=active["cache_tag"], selection=active["selection"],
                         skill=active["skill"]))
        if key:
            seen.add(key)

    log("initial", "initial", active)
    for i, step in enumerate(steps, 1):
        directory = path / "steps" / f"step_{i:04d}"
        proposal = directory / "candidate_skill.md"
        log(f"fast-{i}", step["action"], adapter.lookup(proposal.read_text()) if proposal.exists() else None)
        if i >= 4 and i % 2 == 0:
            directory = path / "slow_update" / f"epoch_{i//2:02d}"
            proposal = directory / "candidate_skill.md"
            action = native.read(directory / "slow_result.json").get("action", "skip")
            log(f"slow-{i//2}", action, adapter.lookup(proposal.read_text()) if proposal.exists() else None)
    text = (path / "best_skill.md").read_text()
    best = adapter.lookup(text)
    if len(rows) != 3 * epochs or best is None or best["cache_tag"] != active["cache_tag"]:
        raise ValueError("Trainer export and history disagree")
    return rows, dict(best, skill=text, tag=best["cache_tag"])


def accounting(folder, ledger=ROOT / "usage.jsonl"):
    """Attributable usage under fair_shared. Includes shared draws, once per chain."""
    folder = Path(folder)
    meta = native.read(folder / "protocol.json")
    rows = native.read(folder / "history.json")
    draws = {r["proposed_tag"] for r in rows if r["proposed_tag"]}
    prefixes = tuple(tag + "/" for tag in draws)
    optimizer = meta["prefix"] + "optimizer/"
    summary = {k: dict(calls=0, tokens=0) for k in ("optimizer", "heuristic")}
    with Path(ledger).open() as stream:
        for line in stream:
            item = json.loads(line)
            path = item["path"].removeprefix("calls/").removeprefix("requests/")
            if path.startswith(optimizer):
                group = summary["optimizer"]
            elif path.startswith(prefixes):
                group = summary["heuristic"]
            else:
                continue
            group["calls"] += 1
            group["tokens"] += item["input_tokens"] + item["output_tokens"]
    return dict(opportunities=len(rows), evaluations=len(draws),
                accepted=sum(r["action"].startswith("accept") for r in rows), **summary)


def run(harness, seed, slot, starter, folder, epochs):
    """Run (or resume) exactly one chain in its own new diagnostics subdirectory."""
    _guard()
    if not __debug__:
        raise RuntimeError("Native trainer requires Python assertions")
    if (type(seed) is not int or seed < 0 or type(slot) is not int or slot not in range(3)
            or type(epochs) is not int or epochs < 1 or not isinstance(starter, str) or not starter.strip()):
        raise ValueError("Expected a seed, slot 0..2, positive epoch count and nonempty starter")
    folder = Path(folder).resolve()
    if HERE not in folder.parents:
        raise ValueError("Use a new chain directory below diagnostics-dec14")
    run_id = getattr(harness, "run_id", "pilot")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id):
        raise ValueError("run_id must be a short alphanumeric label with optional dash/underscore")
    pinned.check_inputs()  # verify pinned upstream and legacy adapter hashes
    model = getattr(harness, "MODEL", "CS/DeepSeek-V4-Flash-FP8")
    cfg = _config(folder, seed, slot, epochs, model)
    meta = dict(seed=seed, slot=slot, epochs=epochs, run_id=run_id,
                run_key_sha=_sha(str(getattr(harness, "run_key", run_id))),
                folder=str(folder.relative_to(HERE)),
                opportunities=3 * epochs, starter_sha=native.digest(starter),
                cases_sha=_sha(harness.CASES), revision=pinned.REVISION,
                adapter_sha=pinned.sha(Path(__file__)), precision_sha=pinned.sha(Path(pinned.__file__)),
                settings_sha=_sha({k:v for k,v in cfg.items() if k not in ("out_root","skill_init")}))
    meta["prefix"] = f"diagnostics-dec14-opt/{run_id}/s{seed}/chain-{slot}/e{epochs}-{_sha(meta)[:20]}/"
    folder.mkdir(exist_ok=True, parents=True)
    with _trainer_lock, (folder / ".train.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _guard()
        stamp = folder / "protocol.json"
        initial = folder / "initial.md"
        if not stamp.exists():
            if any(p.name != ".train.lock" for p in folder.iterdir()):
                raise ValueError("Refusing to overwrite an existing directory")
            native.save(stamp, meta)
        elif native.read(stamp) != meta:
            raise ValueError("Chain protocol changed. Start in a new directory.")
        if not initial.exists():
            initial.write_text(starter)
        elif initial.read_text() != starter:
            raise ValueError("Changed starter on resume")
        adapter = _Adapter(_Bridge(harness, meta), seed, slot, folder)
        adapter.loader = _Loader(adapter.harness)
        if not (folder / "final.json").exists():
            with pinned.six_places(), patch.object(native.backend, "_chat_messages_impl", adapter.chat):
                native.ReflACTTrainer(cfg, adapter).train()
        rows, final = _readout(adapter, starter, folder, epochs)
        if (folder / "final.json").exists():
            if native.read(folder / "final.json") != final or native.read(folder / "history.json") != rows:
                raise ValueError("Saved export or history has changed")
        else:
            native.save(folder / "history.json", rows)
            native.save(folder / "final.json", final)
        return final
