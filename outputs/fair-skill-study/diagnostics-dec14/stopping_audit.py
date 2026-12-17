"""Offline check of the simple-start pilot. No model calls, writes or training imports.
Run in diagnostics-dec14 with python3 -B stopping_audit.py.
"""
import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import fmean

import outer_summary as data

root = Path(__file__).resolve().parent
archive = root / "outer"
read = data.read
manifest = read(archive / "manifest.json")
data.MODEL, data.STARTS = manifest["model"], manifest["starting"]
seeds = manifest["seeds"]


def check(condition, info):
    if not condition:
        raise ValueError(info)


def verify_plan():
    for path, expected in manifest["files"].items():
        check(sha256((root / path).read_bytes()).hexdigest() == expected, path)
    check(data.digest(read(root.parent / "instances.json")) == manifest["training"], "training cases")
    check(len(set(manifest["panels"].values())) == len(seeds), "readout panels")


def compare():
    archived = read(root / "outer_summary.json")["cells"]
    with (root / "usage_report.csv").open() as src:
        usage = list(csv.DictReader(src))
    for b in [36, 72]:
        for arm in ("set", "opt", "evo", "trace"):
            exp = f"simple-{b}-3"
            label = f"{exp}-{arm}"
            rows = [r for r in usage if r["experiment"] == exp and r["arm"] == arm]
            check(sorted(int(r["seed"]) for r in rows) == seeds, label)
            values = [data.cell(seed, label) for seed in seeds]
            for seed, rec in zip(seeds, values):
                for k in ("set", "gain"):
                    check(abs(rec[k]-archived[label][str(seed)][k]) < 1e-10, (label, seed, k))
            print(label, "seed scores", [round(v["set"], 4) for v in values],
                  "means", {k: round(fmean(v[k] for v in values), 5) for k in ("set", "gain")},
                  "totals", {k: sum(int(row[k]) for row in rows)
                             for k in ("train_draws", "cap", "train_tokens", "readout_tokens")})


def later_improvements():
    scores = []
    different = 0
    schedules = set()
    for seed in seeds:
        for slot in range(3):
            base = archive / "runs" / str(seed) / "simple" / "opt"
            folders = [base / f"b{b}-k3" / str(slot) for b in [36, 72]]
            short, long = [read(p / "history.json") for p in folders]
            check(len(short) == 12 and len(long) == 24, "history lengths")
            check(short[0]["skill"] == long[0]["skill"] == data.STARTS["simple"], "initial skill")
            check(short[0]["selection"] == long[0]["selection"], "initial scores")
            check(short[-1]["stage"] == long[11]["stage"] == "slow-4" and
                  long[-1]["stage"] == "slow-8", "checkpoint positions")
            schedules.add(tuple(tuple(s["edit_budget"] for s in read(p/"native/history.json"))
                                for p in folders))
            different += short[-1]["skill"].strip() != long[11]["skill"].strip()
            scores.append([fmean(long[i]["selection"]) for i in [11, 23]])
    print("SkillOpt edit limits", sorted(schedules))
    print("Different epoch-4 documents across training schedules", different, "/", len(scores))
    print("Within 8 epochs, individual selection means at 4 and 8", list(map(fmean, zip(*scores))))
    print("Improved", sum(y > x + 1e-9 for x, y in scores), "/", len(scores))


def evo_replay(init, b):
    """Simulate only a cutoff on the archived adapter. Short paths are right-censored."""
    reasons, stops, changed, actual, scores = Counter(), [], [], [], []
    for seed in seeds:
        label = f"{seed}-{init}-{b}-3-evo.json"
        docs = read(archive / "frozen" / label)
        exported = read(archive / "scores" / label)
        starter = read(archive / "scores" / f"{seed}-simple-unchanged.json")
        check(data.digest(docs) == exported["hash"], "exported set hash")
        check(data.digest([data.STARTS["simple"]]*3) == starter["hash"], "starter hash")
        raw, alternative = [], []
        for slot in range(3):
            path = archive / "runs" / str(seed) / init / "evo" / f"b{b}-k3" / str(slot)
            chain = [read(path / f"evo{j:02d}.json") for j in range(b//3)]
            check(chain[0]["starter"] == data.STARTS["simple"], "starter text")
            check(read(path / "final.json")["text"] == docs[slot], "export text")
            misses, stop = 0, None
            for j, step in enumerate(chain[1:], 1):
                reasons[step.get("skipped", "reuse" if "reused" in step else "scored")] += 1
                if step.get("skipped") != "no-failures":
                    misses = 0 if step.get("outcome") in {"KEPT", "IMPROVED"} else misses+1
                if stop is None and (misses >= 5 or j == 20):
                    stop = j
            stop = stop if stop is not None else len(chain)-1
            stops.append(stop)
            winner = chain[stop]["frontier"][0][0]
            early = winner != chain[-1]["frontier"][0][0]
            if early:
                check(winner == "base", "missing matching readout, no imputation permitted")
                changed.append((seed, slot))
            cells = []
            for saved, doc in [(exported, docs[slot]), (starter, data.STARTS["simple"])]:
                block = []
                for j in range(3*slot, 3*slot+3):
                    obs = saved["rows"][j]
                    key, _ = data.implementation(seed, "readout", j, doc)
                    check(obs["tag"] == key, "different implementation")
                    block.append(obs["scores"])
                cells.append(block)
            raw.append(cells[0])
            alternative.append(cells[int(early)])
        actual.append(data.metrics(raw)["set"])
        scores.append(data.metrics(alternative)["set"])
    print(init, b, "EvoSkill attempts excluding initial", reasons, "cutoffs", stops,
          "changed slots", changed, "observed", fmean(actual), "truncated", fmean(scores))


if __name__ == "__main__":
    verify_plan()
    compare()
    later_improvements()
    for init, budget in [("simple", 36), ("simple", 72), ("format", 36)]:
        evo_replay(init, budget)
