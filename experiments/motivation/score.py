"""Score frozen next-city heuristics on identical maps using the Skill-S TSP objective."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("SKILL_S_SRC", ROOT.parents[1] / "src")).resolve()
LABELS = ("A", "B", "C")
PYTHON_WASM_SHA256 = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"

# Runs only inside WASI (no host mounts, credentials or network) or an isolated Docker
# worker. A fresh namespace per map prevents one map's state from affecting the next.
WORKER = """
import traceback

def get_trace(source, instance, probe=True):
    stage = "load"
    try:
        code = compile(source, "<frozen-heuristic>", "exec")
        if probe:
            stage = "terminal contract probe"
            coords = instance["coordinates"]
            distances = tuple(tuple(math.dist(a, b) for b in coords) for a in coords)
            # After starting at 0 and visiting all but 2 and 3, node 1 can be
            # the current city. Enumerate the two legal options like objective().
            feasible = tuple(sorted((2, 3), key=lambda j: (distances[1][j], j)))
            scope = {"__name__": "candidate"}
            exec(code, scope)
            action = scope["select_next_node"](1, 0, feasible, distances)
            if isinstance(action, bool) or index(action) not in feasible:
                raise ValueError("probe returned an invalid city")
        stage = "full tour"
        scope = {"__name__": "candidate"}
        exec(code, scope)
        actions = []
        objective(instance, scope["select_next_node"], record=actions)
        return {"actions": actions}
    except Exception as error:
        return {"stage":stage, "error":type(error).__name__ + ": " + str(error)[:250],
                "traceback":traceback.format_exc(limit=4)[-1800:]}
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sandbox_traces(source, maps, *, probe=True):
    common = (SOURCE / "skill_s/evaluation.py").read_text() + "\nimport sys, json\n" + WORKER
    wasi_dir = os.environ.get("SKILL_S_WASI_RUNTIME")
    if wasi_dir:
        folder = Path(wasi_dir)
        if sha((folder / "python312.wasm").read_bytes()) != PYTHON_WASM_SHA256:
            raise ValueError("unexpected CPython-WASI binary")
        harness = common + "\nprint(json.dumps(get_trace(*json.loads(sys.argv[1]))))"
        payload = {"harness": harness, "cases": [json.dumps([source, m, probe]) for m in maps]}
        args = ["node", "--no-warnings", "--v8-pool-size=1", "--liftoff-only",
                "--wasm-num-compilation-tasks=1", "--wasm-max-mem-pages=2048",
                "--max-old-space-size=64", str(folder / "runner.mjs")]
    else:
        harness = common + "\nsource, maps, probe = json.load(sys.stdin)\njson.dump([get_trace(source, m, probe) for m in maps], sys.stdout)"
        payload = [source, maps, probe]
        args = ["docker", "run", "--rm", "-i", "--pull=never", "--network=none",
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--user=65534:65534", "--memory=256m", "--pids-limit=32", "--cpus=1",
                "--entrypoint", "python", os.environ.get("SKILL_S_WORKER_IMAGE", "python:3.12-slim"),
                "-I", "-B", "-S", "-c", harness]
    # Do not forward provider credentials to the host-side runner either.
    proc = subprocess.run(args, input=json.dumps(payload), text=True, timeout=300,
                          capture_output=True, env={"PATH": os.environ["PATH"], "HOME": str(Path.home())})
    if proc.returncode:
        raise RuntimeError(f"heuristic worker exited {proc.returncode}: {proc.stderr[-600:]}")
    records = json.loads(proc.stdout)
    return {m["id"]: row for m, row in zip(maps, records, strict=True)}


def score_candidate(source, maps):
    records = sandbox_traces(source, maps)
    sys.path.insert(0, str(SOURCE))
    from skill_s.evaluation import replay_cost

    lengths, traces, errors = {}, {}, {}
    for m in maps:
        map_id = m["id"]
        row = records[map_id]
        if "actions" not in row:
            if "stage" not in row:
                raise RuntimeError(f"{map_id}: sandbox infrastructure error: {row}")
            errors[map_id] = row
            continue
        actions = row["actions"]
        try:
            if sorted(actions) != list(range(1, m["n"])):
                raise ValueError("invalid tour")
            distance = replay_cost(m, actions)
            if not math.isfinite(distance) or distance <= 0:
                raise ValueError("invalid length")
        except (ValueError, TypeError, IndexError) as err:
            errors[map_id] = {"stage": "validation", "error": str(err)}
            continue
        lengths[map_id] = distance
        traces[map_id] = actions
    return lengths, traces, errors


def write_atomic(path, content):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def main(round_name):
    if not round_name or Path(round_name).name != round_name or round_name in (".", ".."):
        raise ValueError("expected one local round name")
    directory = ROOT / "runs" / round_name
    data = (ROOT / "data/maps.json").read_bytes()
    maps = json.loads(data)
    labels = [label for label in LABELS if (directory / f"{label}.py").is_file()]
    if not {"A", "B"} <= set(labels):
        raise ValueError("both A.py and B.py are required")
    lengths, traces, errors = {}, {}, {}
    hashes = {"maps": sha(data)}
    for label in labels:
        code = (directory / f"{label}.py").read_bytes()
        hashes[label] = sha(code)
        lengths[label], traces[label], errors[label] = score_candidate(code.decode("utf-8"), maps)
        print(f"{label}: {len(lengths[label])} validated tours; {len(errors[label])} failures", flush=True)
    buf = io.StringIO()
    fields = ["id", "clusters", "sigma", "n", *LABELS]
    rows = csv.DictWriter(buf, fieldnames=fields)
    rows.writeheader()
    for m in maps:
        row = {key: m[key] for key in fields[:4]}
        row.update({label: lengths[label].get(m["id"], "") for label in labels})
        rows.writerow(row)
    write_atomic(directory / "errors.json", json.dumps(errors, indent=2) + "\n")
    write_atomic(directory / "tours.json", json.dumps(traces, separators=(",", ":")) + "\n")
    write_atomic(directory / "score-inputs.json", json.dumps(hashes, indent=2) + "\n")
    write_atomic(directory / "scores.csv", buf.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", help="folder under runs containing A.py, B.py and optionally C.py")
    main(parser.parse_args().round)
