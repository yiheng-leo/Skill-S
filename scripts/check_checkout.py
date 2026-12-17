"""Offline checkout checks for the routing study. This script sends no model requests."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "outputs" / "fair-skill-study"
ROUTING = STUDY / "diagnostics-dec14" / "routing-dec17"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify():
    if not __debug__:
        raise RuntimeError("Use Python without -O so that all verification checks run.")
    for variable in ("CITYU_API_KEY", "CITYU_API_KEYS", "CITYU_KEYS_FILE", "OPENAI_API_KEY"):
        os.environ.pop(variable, None)
    sys.path.insert(0, str(ROUTING))
    import train
    import preview36
    import h20_allowance

    assert train.ROOT == ROUTING
    assert train.env.WASM.resolve().is_relative_to(ROOT)
    assert train.c.opt.native.UPSTREAM.resolve() == ROOT / "third_party/SkillOpt"
    assert train.CASES == read(ROUTING / "panels.json")
    assert train.c.skills == read(ROUTING.parent / "inner-design.json")["texts"]
    assert preview36.TRIAL == read(ROUTING / "preview36/test-panel.json")
    assert train.digest(preview36.TRIAL) == read(ROUTING / "preview36/scope.json")["preview"]
    assert train.START == read(ROUTING / "design.json")["starters"]
    training = read(ROUTING / "training.json")
    assert training["manifest"] == train.digest(read(ROUTING / "design.json"))
    assert training["tasks"] == train.digest(train.TASK)
    assert training["upstream"] == train.c.opt.pinned.REVISION
    for name in ("set20.py", "native20.py", "train.py"):
        assert train.sha(ROUTING / name) == training[name], name
    for name, checksum in read(ROUTING / "h20-operations.json")["files"].items():
        assert train.sha(ROUTING / name) == checksum, name
    h20_allowance.validate()
    texts = read(ROUTING / "inputs/checkpoint9-skills.json")
    for start, teams in texts["conditions"].items():
        assert teams["Skill-S"][0]["skill"] == train.START[start]
        assert len(teams["SkillOpt"]) == len(teams["Skill-S"]) == 3
    for name, info in read(ROOT / "provenance/paths.json").items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == info["checkout"], name
    print("Frozen routing inputs match. 56 design, 24 selection, 80 test, 80 separate preview.")
    if shutil.disk_usage(ROOT).free >= 40.25 * 2**30:
        train.offline()
    else:
        print("Below the training disk floor. Skipping train.offline().")
        for name, checksum in train.c.opt.pinned.SOURCE_HASHES.items():
            assert train.sha(train.c.opt.native.UPSTREAM / name) == checksum
    # A constant JSON response checks the WASI runtime without evaluating a heuristic.
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js 20+ is required for the WASI worker.")
    job = {"harness": 'print("{\\"ok\\": true}")', "cases": ["[]"]}
    worker = subprocess.run(
        [node, "--no-warnings", "--v8-pool-size=1", "--wasm-num-compilation-tasks=1",
         "--wasm-max-mem-pages=2048", "--max-old-space-size=64", str(ROUTING / "worker.mjs")],
        input=json.dumps(job) + "\n", capture_output=True, text=True, timeout=30,
        env={"PATH": os.defpath}, check=True,
    )
    if json.loads(worker.stdout) != [{"ok": True}]:
        raise RuntimeError(f"Unexpected worker response: {worker.stdout[:180]}")
    print("WASI runtime ready. No API calls or training.")


if __name__ == "__main__":
    verify()
