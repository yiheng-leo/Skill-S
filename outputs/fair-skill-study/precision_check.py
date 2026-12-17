"""Read-only verification, no training, live harness, model service or generated code.

Run in the Skill-S venv with python -B precision_check.py. Reconstruct all
archived neutral training prompts and check the real native validation gate.
"""
import hashlib
import json
import os
import re
import sys
from collections import Counter
from unittest.mock import patch

sys.dont_write_bytecode = True
import precision_native as adapter

ROOT = adapter.ROOT
read = adapter.read


def offline_only(event, args):
    """Prevent network/process calls and file writes even from transitive imports."""
    if (event.startswith(("socket.", "subprocess.")) or
            event in {"os.exec", "os.system", "os.posix_spawn", "os.mkdir", "os.remove",
                      "os.rename", "os.link", "os.symlink", "os.truncate", "os.rmdir"} or
            (event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT |
                                            os.O_TRUNC | os.O_APPEND))):
        raise SystemExit(f"Offline check blocked operation: {event}")


def block_training(*args, **kwargs):
    raise SystemExit("Unexpected request to start training or call a model")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class Recorder:
    """Capture requests only, including physical names and explicit seeds."""
    FAMILIES = ("tsp", "cvrp", "bp")

    def __init__(self, cases):
        self.CASES = cases
        self.last = None

    def llm(self, key, prompt, **kw):
        self.last = key, prompt, kw
        return "offline sentinel"

    def evaluate(self, key, text, mode):
        return dict(tag=key, skill=text, mode=mode)


def checked_request(client, messages, role, req):
    response, _ = client.chat(messages, req["max_tokens"], 1, role, role="optimizer")
    assert response == "offline sentinel"
    key, prompt, kw = client.harness.shared.last
    sig = digest(messages)
    expected = (f"fair-forward-native/{client.seed}/chain-{client.slot}/optimizer/"
                f"{client.step}/{role}-{sig}")
    assert key == expected and prompt == messages[1]["content"]
    assert kw["system"] == messages[0]["content"]
    assert kw["temperature"] == req["temperature"] and kw["max_tokens"] == req["max_tokens"]
    return key, kw.get("seed")


def expected_display(old, rows):
    """Reference implementation on archived plain text, independent of the formatter."""
    by_id = {r["id"]: r for r in rows}
    parts = re.split(r"^#### Task (design-[a-z]+-\d+): ", old, flags=re.M)
    assert len(parts) == 41 and set(parts[1::2]) == set(by_id)
    for i in range(1, len(parts), 2):
        tid = parts[i]
        parts[i] = "#### Task " + tid + ": "
        for side in ("prev", "curr"):
            row = by_id[tid][side]
            mark = "PASS" if row["hard"] else "FAIL"
            prefix = f"- {side.title()} epoch: {mark} (soft="
            z = row["soft"]
            old_number = f"{prefix}{z:.2f})"
            assert parts[i+1].count(old_number) == 1
            parts[i+1] = parts[i+1].replace(old_number, f"{prefix}{z:.6f})")
    return "".join(parts)


def check_boundary(folder, cache, client, original, counts, used):
    from skillopt.optimizer import slow_update, meta_skill

    prev, curr = folder / "rollout_prev", folder / "rollout_curr"
    a, b = (read(p / "adapter-results.json") for p in (prev, curr))
    pairs = slow_update.build_comparison_pairs(a, b, a, str(prev), str(curr))
    rows = read(folder / "comparison_pairs.json")
    assert len(rows) == 20
    assert [{k: p[k] for k in rows[0]} for p in pairs] == rows
    before = digest(pairs)
    old = original(pairs)
    assert old.count("soft=0.01)") == 40
    new = expected_display(old, rows)
    assert slow_update.format_comparison_text(pairs) == new
    assert meta_skill.format_comparison_text(pairs) == new
    assert digest(pairs) == before
    for role in ("slow_update", "meta_skill"):
        request_path, = cache.glob(f"{role}-*.json")
        req = read(request_path)["request"]
        messages = req["messages"]
        assert digest(messages) == request_path.stem.rsplit("-", 1)[1]
        user = messages[-1]["content"]
        assert user.endswith(old)
        key_a, seed_a = checked_request(client, messages, role, req)
        full = [messages[0], dict(messages[1], content=user[:-len(old)] + new)]
        key_b, seed_b = checked_request(client, full, role, req)
        assert key_a != key_b and seed_a == seed_b and seed_b is not None
        assert seed_b not in used
        used.add(seed_b)
        counts[role] += 1
    counts["boundaries"] += 1
    counts["paired_rows"] += len(rows)
    for p in rows:
        x, y = p["prev"]["soft"], p["curr"]["soft"]
        if abs(x-y) * 10000 > 1e-9:
            counts["changed"] += 1
            counts["visible_2dp"] += f"{x:.2f}" != f"{y:.2f}"
            counts["visible_6dp"] += f"{x:.6f}" != f"{y:.6f}"


def check_gate(folder, candidate, previous, row, step, counts):
    from skillopt.evaluation.gate import evaluate_gate

    event = read(folder / ("step_record.json" if row["stage"].startswith("fast") else "slow_result.json"))
    assert len(candidate["selection"]) == len(previous["selection"]) == 36
    stored = event["selection_soft"]
    score = sum((v+100)/10000 for v in previous["selection"]) / 36
    assert stored == sum((v+100)/10000 for v in candidate["selection"]) / 36
    result = evaluate_gate(candidate_skill=candidate["skill"], cand_hard=event["selection_hard"],
                           cand_soft=stored, current_skill=previous["skill"], current_score=score,
                           best_skill=previous["skill"], best_score=score, best_step=0,
                           global_step=step, metric="soft")
    assert result.action == event["action"] == row["action"]
    assert result.current_skill == row["skill"]
    counts["gate_checks"] += 1
    counts["accepted"] += result.action.startswith("accept")


def check_chain(old_seed, slot, starts, recorder, original, counts, used):
    import native_baseline

    adapter.disk_guard()
    seed = old_seed + 200
    folder = ROOT / "neutral-native" / f"seed-{old_seed}" / f"chain-{slot}"
    cache = ROOT / "calls/fair-neutral-native" / str(old_seed) / f"chain-{slot}/optimizer"
    cfg = read(folder / "native/config.json")
    assert cfg["gate_metric"] == "soft" and cfg["slow_update_gate_with_selection"]
    assert cfg["longitudinal_traj_char_budget"] == cfg["longitudinal_parse_retries"] == 0
    harness = adapter.PrecisionHarness(recorder, seed, slot)
    client = native_baseline.RoutingAndPacking(harness, seed, slot, folder)
    # Never call .rollout(), which normally writes files.
    start = harness.evaluate(f"fair-common/{seed}/initial/{slot}", starts[slot])
    assert start["cache_tag"] == f"fair-forward-common/{seed}/initial/{slot}"
    assert (folder / "initial.md").read_text() == starts[slot]
    members = {m["tag"]: m for m in map(read, (folder / "members").glob("*.json"))}
    history = read(folder / "history.json")
    assert len(history) == 12 and history[0]["stage"] == "initial"
    for idx, row in enumerate(history[1:], 1):
        client.step = row["stage"]
        stage, j = client.step.split("-")
        candidate = members[row["proposed_tag"]]
        ev = harness.evaluate(f"fair-skillopt/{seed}/chain-{slot}/{client.step}", candidate["skill"])
        assert ev["cache_tag"] == f"fair-forward-native/{seed}/chain-{slot}/{client.step}"
        if stage == "slow":
            rec = folder / f"native/slow_update/epoch_{int(j):02}"
            check_boundary(rec, cache/client.step, client, original, counts, used)
        else:
            rec = folder / f"native/steps/step_{int(j):04}"
            for path in (cache/client.step).glob("*.json"):
                role, sha = path.stem.rsplit("-", 1)
                req = read(path)["request"]
                assert sha == digest(req["messages"])
                key, explicit = checked_request(client, req["messages"], role, req)
                assert explicit is None and key.endswith(path.stem)
                counts[role] += 1
        check_gate(rec, candidate, members[history[idx-1]["tag"]], row, idx, counts)


def main():
    if not __debug__:
        raise SystemExit("Checks require assertions enabled")
    sys.addaudithook(offline_only)
    starters = adapter.check_inputs()
    import native_baseline
    from skillopt.engine.trainer import ReflACTTrainer
    from skillopt.optimizer import slow_update, meta_skill
    from skillopt.evaluation import gate

    counts, used = Counter(), set()
    original, old_gate = slow_update.format_comparison_text, gate.evaluate_gate
    recorder = Recorder(read(ROOT / "instances.json"))
    with patch.object(ReflACTTrainer, "train", block_training), \
            patch.object(native_baseline.backend, "_chat_messages_impl", block_training), \
            adapter.six_places():
        assert gate.evaluate_gate is old_gate
        for old_seed in (301, 302, 303, 401, 402, 403):
            for slot in range(3):
                check_chain(old_seed, slot, starters, recorder, original, counts, used)
    assert slow_update.format_comparison_text is meta_skill.format_comparison_text is original
    assert gate.evaluate_gate is old_gate
    assert "fair_shared" not in sys.modules
    assert counts == Counter(boundaries=54, paired_rows=1080, changed=52, visible_2dp=0,
                             visible_6dp=52, meta_skill=54, slow_update=54, analyst=849,
                             merge=369, ranking=30, gate_checks=198, accepted=23), counts
    assert len(used) == 108
    for rejected in ("fair-common/301/initial/0", "fair-common/501/initial/9",
                     "fair-common/0501/initial/0",
                     "fair-skillopt/602/chain-0/slow-1", "fair-neutral-native/601/chain-0/fast-1",
                     "fair-common/501/initial/2/../1", "fair-common/501/initial/0/extra"):
        try:
            adapter.cache_tag(rejected)
        except RuntimeError:
            continue
        raise AssertionError("Accepted prohibited tag")
    with patch.object(adapter.shutil, "disk_usage", return_value=type("Disk", (), {"free": 40 * 2**30})):
        try:
            adapter.disk_guard()
        except SystemExit:
            pass
        else:
            raise AssertionError("Missing disk guard")
    print("PASS. Archived training records only. No file writes, network or training.")
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
