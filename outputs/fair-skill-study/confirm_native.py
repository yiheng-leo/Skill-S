"""Native SkillOpt for the confirm study. Importing this module starts nothing.

Only the explicit 'run SEED SLOT' command invokes the existing paid trainer.
Use one process per chain. Native scores and the strict validation gate stay
unchanged. The two longitudinal prompts alone display six decimal places.
"""
import argparse
import fcntl
import hashlib
import json
import re
import shutil
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "confirm-study"
COMMON = "fair-confirm-common"
NATIVE = "fair-confirm-native"
COHORTS = {701: (701, 702, 703), 801: (801, 802, 803)}
SEEDS = tuple(s for block in COHORTS.values() for s in block)
STARTERS = ROOT / "neutral-study/common.json"
UPSTREAM = Path(__file__).resolve().parents[2] / 'third_party/SkillOpt'
REVISION = "1729976294d07511131d391063da5fce22353d60"
SOURCE_HASHES = {
    "skillopt/engine/trainer.py": "e8ca7ac37e783f6dd8705eff6734360c22510d2d41504797bd227645793e78bc",
    "skillopt/evaluation/gate.py": "9a80059b738ae693d83330d0be3745a1e2d72d2eb9e2d2d49c5852b7d68006dd",
    "skillopt/optimizer/slow_update.py": "4d0dc6a096b6773bceb3c5163673877ad7868a987f3b4d8cb6b32a26f59ddb63",
    "skillopt/optimizer/meta_skill.py": "27fb77d5807511844df861d48ce225277f3014c86d306b0c016d88792b2035f1",
    "configs/_base_/default.yaml": "7e2c06024af2e8c8efe4b9681d26fd6a1dfa5b19e8123b9e764dd26ba98f6bd2",
}
FLOOR = 40 * 2**30
LONG_ROLES = ("slow_update", "meta_skill")


def disk_guard():
    if shutil.disk_usage(ROOT).free <= FLOOR:
        # The upstream optimizer catches Exception and continues after a failed
        # proposal. A disk stop must interrupt the whole chain instead.
        raise SystemExit("Stopping before further work at the 40 GiB free-space floor")


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_inputs():
    """Validate the old manifest without loading the live harness or its gateway."""
    disk_guard()
    frozen = read(ROOT / "neutral-study/locked.json")
    require(frozen["skillopt"] == REVISION, "The locked upstream revision changed")
    for name, expected in SOURCE_HASHES.items():
        require(sha(UPSTREAM / name) == expected, f"Unexpected upstream source: {name}")
    for name in ("native_baseline.py", "fair_shared.py", "instances.json"):
        require(sha(ROOT / name) == frozen["training_code"][name], f"Changed input: {name}")
    starters = read(STARTERS)
    sig = hashlib.sha256(json.dumps(starters, sort_keys=True, ensure_ascii=False,
                                   separators=(",", ":")).encode()).hexdigest()
    require(len(starters) == len(set(starters)) == 3 and
            all(v["initial_sha"] == sig for v in frozen["panels"].values()),
            "Initial documents differ from the neutral experiment")
    return starters


def check_ids(seed, slot):
    require(type(seed) is int and seed in SEEDS and type(slot) is int and slot in range(3),
            "Expected a confirm training seed and chain slot 0, 1, or 2")


def cache_tag(tag):
    """Only native training calls. No readout or previously used prefix."""
    m = re.fullmatch(r"fair-common/([78]0[123])/initial/([012])", tag)
    if m:
        seed, slot = map(int, m.groups())
        check_ids(seed, slot)
        return f"{COMMON}/{seed}/initial/{slot}"
    m = re.fullmatch(r"fair-skillopt/([78]0[123])/chain-([012])/"
                     r"(fast-[1-8]|slow-[2-4]|optimizer/(?:fast-[1-8]/(?:analyst|merge|ranking)"
                     r"|slow-[2-4]/(?:slow_update|meta_skill))-[0-9a-f]{64})", tag)
    require(m, "Unexpected native training tag")
    seed, slot = int(m[1]), int(m[2])
    check_ids(seed, slot)
    return f"{NATIVE}/{seed}/chain-{slot}/{m[3]}"


def longitudinal_seed(seed, slot, step, role):
    """One slow and one meta request per epoch. No prompt or cache fingerprint."""
    check_ids(seed, slot)
    require(role in LONG_ROLES and step in ("slow-2", "slow-3", "slow-4"),
            "Unexpected longitudinal call")
    key = [NATIVE, seed, slot, step, role]
    return int(hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:7], 16)


class _DisplayedScore(float):
    """A display-only view. No rounded float is ever stored back on an item."""
    def __format__(self, spec):
        require(spec == ".2f", "Upstream longitudinal format changed")
        return super().__format__(".6f")


@contextmanager
def six_places():
    """Scope a presentation-only override to the two existing module bindings."""
    import native_baseline  # imports the same SkillOpt code as the neutral study
    from skillopt.optimizer import meta_skill, slow_update

    require(native_baseline.UPSTREAM.resolve() == UPSTREAM.resolve(), "Wrong SkillOpt path")
    for module in (meta_skill, slow_update):
        require(Path(module.__file__).resolve().is_relative_to(UPSTREAM.resolve()),
                "SkillOpt module loaded outside the pinned checkout")
    original = slow_update.format_comparison_text
    require(meta_skill.format_comparison_text is original, "Unexpected meta formatter binding")

    def display(pairs, traj_char_budget=0):
        views = []
        for pair in pairs:
            view = dict(pair)
            for key in ("prev", "curr"):
                view[key] = dict(pair[key], soft=_DisplayedScore(pair[key]["soft"]))
            views.append(view)
        return original(views, traj_char_budget=traj_char_budget)

    with patch.object(slow_update, "format_comparison_text", display), \
            patch.object(meta_skill, "format_comparison_text", display):
        yield


class PrecisionHarness:
    """Route native_baseline's logical requests to the new physical cache."""
    def __init__(self, shared, seed, slot):
        check_ids(seed, slot)
        self.shared, self.seed, self.slot = shared, seed, slot
        self.CASES, self.FAMILIES = shared.CASES, shared.FAMILIES
        self.initial = f"{COMMON}/{seed}/initial/{slot}"
        self.prefix = f"{NATIVE}/{seed}/chain-{slot}/"

    def evaluate(self, tag, skill, mode="sequential"):
        disk_guard()
        key = cache_tag(tag)
        require(mode == "sequential" and (key == self.initial or
                (key.startswith(self.prefix) and "/optimizer/" not in key)),
                "Wrong chain or evaluator mode")
        if key == self.initial:
            require(skill == read(STARTERS)[self.slot], "Changed shared starting text")
        rec = self.shared.evaluate(key, skill, mode=mode)
        require((rec["tag"], rec["skill"], rec["mode"]) == (key, skill, mode),
                "Mismatched candidate record")
        return dict(rec, tag=tag, cache_tag=key)

    def llm(self, tag, prompt, *, system, max_tokens, temperature):
        disk_guard()
        key = cache_tag(tag)
        require(key.startswith(self.prefix + "optimizer/"), "Wrong optimizer chain")
        step, event = key.split("/")[-2:]
        role, sig = event.rsplit("-", 1)
        messages = [dict(role="system", content=system), dict(role="user", content=prompt)]
        require(hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest() == sig,
                "Message fingerprint does not match native optimizer tag")
        kw = dict(system=system, max_tokens=max_tokens, temperature=temperature)
        if role in LONG_ROLES:
            kw["seed"] = longitudinal_seed(self.seed, self.slot, step, role)
        # As before, all fast calls derive their seed from their full cache tag.
        return self.shared.llm(key, prompt, **kw)


def run(seed, slot):
    """Explicit live entry point. Use a separate process for each chain."""
    check_ids(seed, slot)
    starters = check_inputs()
    require(__debug__, "The upstream trainer requires Python assertions enabled")
    import native_baseline as native
    import fair_shared as shared

    require(shared.MODEL == "CS/DeepSeek-V4-Flash-FP8", "Unexpected shared model")
    harness = PrecisionHarness(shared, seed, slot)
    folder = OUT / f"seed-{seed}" / f"chain-{slot}"
    folder.mkdir(parents=True, exist_ok=True)
    metadata = dict(seed=seed, slot=slot, revision=REVISION, display_decimals=6,
                    initial=harness.initial, starter_sha=sha(STARTERS),
                    shared_sha=sha(ROOT / "fair_shared.py"), adapter_sha=sha(Path(__file__)),
                    explicit_seeds={f"{step}/{role}": longitudinal_seed(seed, slot, step, role)
                                    for step in ("slow-2", "slow-3", "slow-4")
                                    for role in LONG_ROLES})

    # fair_shared.evaluate calls its own llm directly for the two heuristic drafts.
    # Cover these requests too without changing their tags, seed or model settings.
    base_llm = shared.llm

    def guarded(*args, **kwargs):
        disk_guard()
        return base_llm(*args, **kwargs)

    with (folder / ".train.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        disk_guard()
        stamp = folder / "precision.json"
        if stamp.exists():
            require(read(stamp) == metadata, "Forward chain parameters changed on resume")
        else:
            # An external launcher may stage the verified starter before dispatch.
            allowed = {".train.lock", "initial.md"}
            require(all(p.name in allowed for p in folder.iterdir()),
                    "Refusing to resume an unmarked chain")
            initial = folder / "initial.md"
            require(not initial.exists() or initial.read_text() == starters[slot],
                    "The staged confirm starter has changed")
            native.save(stamp, metadata)
        with six_places(), patch.object(shared, "llm", guarded):
            native.run(harness, seed, slot, starters[slot], folder)
        final = read(folder / "final.json")
        require(final["skill"] == (folder / "native/best_skill.md").read_text() and
                final["cache_tag"] == cache_tag(final["tag"]),
                "Export does not match the trainer's best skill or record")
        return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run",))
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("slot", type=int, choices=range(3))
    args = parser.parse_args()
    run(args.seed, args.slot)
