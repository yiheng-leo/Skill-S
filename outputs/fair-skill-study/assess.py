"""Lock both methods' final documents, regenerate programs, then score on a new panel."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from random import Random
from statistics import fmean, stdev
import tempfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "confirmation"
METHODS = ("Skill-S", "SkillOpt")
SEEDS = (101, 102, 103)
FAMILIES = ("tsp", "cvrp", "bp")
REPS = 3
NSLOTS = 3
NCASES = 40
PANEL_KEY = "fair-skill-study/confirmation/20261212/v1"
ORDER = "mean independent draws per skill and instance; max across slots; mean across instances"
PROTOCOL = dict(seeds=SEEDS, methods=METHODS, draws=REPS, slots=NSLOTS,
                families=FAMILIES, panel_key=PANEL_KEY, n_per_family=NCASES,
                drafts_per_draw_and_family=2, aggregation=ORDER)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        json.dump(obj, handle, indent=1, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
        tmp = Path(handle.name)
    tmp.replace(path)


def validate_docs(value):
    if set(value) != set(METHODS):
        raise ValueError(f"Required methods: {METHODS}")
    docs = {}
    for method in METHODS:
        bank = value[method]
        if set(bank) != {str(s) for s in SEEDS}:
            raise ValueError(f"Missing or extra seed for {method}")
        docs[method] = {}
        for seed, skills in bank.items():
            if not isinstance(skills, list) or len(skills) != NSLOTS or not all(
                    isinstance(x, str) and x.strip() for x in skills):
                raise ValueError(f"{method} seed {seed} requires three frozen text strings")
            docs[method][seed] = skills
    return docs


def trainer_outputs():
    docs = {method: {} for method in METHODS}
    for seed in SEEDS:
        candidates = read(ROOT / "skills" / f"seed-{seed}" / "final.json")
        docs["Skill-S"][str(seed)] = [doc["skill"] for doc in candidates["docs"]]
        docs["SkillOpt"][str(seed)] = [
            read(ROOT / "skillopt" / f"seed-{seed}" / f"chain-{slot}" / "final.json")["skill"]
            for slot in range(NSLOTS)]
    return docs


def lock(path=None):
    docs = validate_docs(read(path) if path is not None else trainer_outputs())
    data = {"protocol": PROTOCOL, "docs": docs, "signature": digest([PROTOCOL, docs])}
    target = OUT / "frozen.json"
    if target.exists():
        if read(target)["signature"] != data["signature"]:
            raise ValueError("Both portfolios already frozen under a different signature")
    else:
        write(target, data)
    return data["signature"]


def get_locked():
    data = read(OUT / "frozen.json")
    docs = validate_docs(data["docs"])
    if digest([PROTOCOL, docs]) != data["signature"] or digest(PROTOCOL) != digest(data["protocol"]):
        raise ValueError("Frozen protocol or documents changed")
    return docs, data["signature"]


def make_panel(benchmarks, *, panel_key=None):
    rows = []
    for family in FAMILIES:
        for i in range(NCASES):
            distribution, size = i % 2, i // 2 % 2
            seed = int(digest([PANEL_KEY if panel_key is None else panel_key, family, i])[:12], 16)
            if family == "tsp":
                group = ("uniform", "clustered")[distribution]
                obj = benchmarks.tsp((20, 36)[size], distribution=group, seed=seed)
            elif family == "cvrp":
                group = ("normal-capacity", "tight-capacity")[distribution]
                obj = benchmarks.cvrp((16, 28)[size], capacity=(40, 18)[distribution], seed=seed)
            else:
                group = ("small-items", "larger-items")[distribution]
                obj = benchmarks.bin_packing((40, 64)[size], scale=(32, 58)[distribution], seed=seed)
            rows.append(dict(obj, id=f"confirm-{family}-{i + 1:02d}", group=group, size=size))
    return rows


def score_draw(programs, panel, shared, *, output=None):
    vector, errors = [], []
    for family in FAMILIES:
        cases = [c for c in panel if c["family"] == family]
        source = programs[family]
        key = digest([source, cases, "batch8", "score-v1"])
        file = (OUT if output is None else output) / "program-scores" / f"{key}.json"
        if file.exists():
            result = read(file)
        else:
            values = []
            for pos in range(0, len(cases), 8):
                batch = cases[pos:pos + 8]
                responses = (shared.execute(source, batch) if source.strip()
                             else [dict(error="No valid retained code") for _ in batch])
                for case, row in zip(batch, responses, strict=True):
                    score = 100 * (shared.evaluation.reference_cost(case) / row["cost"] - 1) if "cost" in row else -100.
                    values.append(dict(case=case["id"], score=score, **row))
            result = {"rows": values}
            write(file, result)
        for case, row in zip(cases, result["rows"], strict=True):
            if case["id"] != row["case"]:
                raise ValueError("Case order changed")
            vector.append(row["score"])
            if "error" in row:
                errors.append({"case": row["case"], "error": row["error"]})
    return vector, errors


def draw_one(job, shared):
    method, seed, slot, rep, skill = job
    tag = f"fair-confirm/{seed}/{slot}/{rep}/{digest(skill)[:24]}"
    record = shared.evaluate(tag, skill)
    return {"method": method, "seed": seed, "slot": slot, "rep": rep, "skill_sha": digest(skill),
            "tag": tag, "sources": record["sources"]}


def run(workers):
    import fair_shared as shared
    docs, signature = get_locked()
    jobs = [(m, seed, slot, rep, docs[m][str(seed)][slot])
            for seed in SEEDS for rep in range(1, REPS + 1) for slot in range(NSLOTS) for m in METHODS]
    # Finish all independent fresh searches before computing any confirmation scores.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(lambda j: draw_one(j, shared), jobs))
    panel = make_panel(shared.benchmarks)
    known = {digest({k: v for k, v in obj.items() if k not in {"id", "group", "size", "seed"}})
             for batch in shared.CASES.values() for obj in batch}
    fingerprints = [digest({k: v for k, v in obj.items() if k not in {"id", "group", "size", "seed"}})
                    for obj in panel]
    if len(set(fingerprints)) != len(panel) or known.intersection(fingerprints):
        raise ValueError("Duplicate confirmation instance")
    write(OUT / "instances.json", panel)
    bank = defaultdict(lambda: defaultdict(list))
    for row in records:
        vector, errors = score_draw(row["sources"], panel, shared)
        bank[row["method"]][str(row["seed"])].append({**row, "scores": vector, "errors": errors})
    write(OUT / "scores.json", {"signature": signature, "panel_sha": digest(panel), "results": bank})
    write(OUT / "results.json", summary(bank, panel))


def metrics(records, panel, *, n_reps=REPS):
    if len(records) != NSLOTS * n_reps:
        raise ValueError("Incomplete draws")
    per_skill = []
    for slot in range(NSLOTS):
        rows = sorted((r for r in records if r["slot"] == slot), key=lambda x: x["rep"])
        if ([r["rep"] for r in rows] != list(range(1, n_reps + 1)) or
                any(len(r["scores"]) != len(panel) for r in rows)):
            raise ValueError("Inconsistent replicate or instance counts")
        per_skill.append([fmean(vals) for vals in zip(*(r["scores"] for r in rows), strict=True)])
    teams = [max(v) for v in zip(*per_skill, strict=True)]
    single = max(fmean(v) for v in per_skill)
    return {"set": fmean(teams), "best_single": single, "gain": fmean(teams) - single,
            "by_family": {f: fmean(s for s, c in zip(teams, panel) if c["family"] == f) for f in FAMILIES},
            "invalid_case_draws": sum(len(r["errors"]) for r in records),
            "per_instance_set": teams, "per_instance_skill": per_skill}


def interval(diffs, panel):
    # Resample the same case IDs for both methods and all seeds within each design stratum.
    grouped = defaultdict(list)
    for c, d in zip(panel, diffs, strict=True):
        grouped[c["family"], c["group"], c["size"]].append(d)
    rng = Random(47281)
    draws = sorted(fmean(x for g in grouped.values() for x in rng.choices(g, k=len(g)))
                   for _ in range(5000))
    return [draws[124], draws[4874]]


def summary(bank, panel, seeds=SEEDS):
    by = {m: {str(seed): metrics(bank[m][str(seed)], panel) for seed in seeds} for m in METHODS}
    avg = {m: {k: fmean(s[k] for s in by[m].values()) for k in ("set", "best_single", "gain")}
           for m in METHODS}
    for m in METHODS:
        avg[m]["by_family"] = {f: fmean(s["by_family"][f] for s in by[m].values()) for f in FAMILIES}
    deltas = {str(s): by[METHODS[0]][str(s)]["set"] - by[METHODS[1]][str(s)]["set"] for s in seeds}
    diffs = [fmean(by[METHODS[0]][str(s)]["per_instance_set"][i] -
                   by[METHODS[1]][str(s)]["per_instance_set"][i] for s in seeds)
             for i in range(len(panel))]
    return {"methods": avg, "per_training_seed": by,
            "paired_set_delta_Skill_S_minus_SkillOpt": fmean(deltas.values()), "paired_per_seed": deltas,
            "training_seed_delta_sample_sd": stdev(deltas.values()),
            "conditional_paired_case_interval_95": interval(diffs, panel),
            "interpretation": "Interval covers instance sampling within strata, conditional on these three training runs and program draws. Report all seed deltas separately. Per-instance max assumes an oracle."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="command", required=True)
    cmd.add_parser("freeze").add_argument("input", nargs="?", type=Path, help="optional file of method -> seed string -> three skill strings; defaults to native trainer outputs")
    cmd.add_parser("run").add_argument("--workers", type=int, choices=range(1, 5), default=2)
    cmd.add_parser("summary")
    args = cli.parse_args()
    if args.command == "freeze":
        print(lock(args.input))
    elif args.command == "run":
        run(args.workers)
    else:
        _, sig = get_locked()
        scores = read(OUT / "scores.json")
        panel = read(OUT / "instances.json")
        if scores["signature"] != sig or scores["panel_sha"] != digest(panel):
            raise ValueError("Score provenance mismatch")
        result = summary(scores["results"], panel)
        write(OUT / "results.json", result)
        print(json.dumps(result["methods"], indent=2))


if __name__ == "__main__":
    main()
