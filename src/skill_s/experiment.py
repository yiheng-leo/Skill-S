"""Run the Skill-S outer search with fixed-skill inner designs and frozen final testing."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from dataclasses import asdict
from pathlib import Path
from random import Random
from statistics import fmean
import tempfile

from . import benchmarks
from .agent import InvalidCandidate, design_heuristic
from .backends import ChatModel, DockerEvaluator
from .evaluation import CONTRACT, TASKS, gap, reference_cost
from .outer import FAMILIES, FORMAT, Member, proposal, report, survivors, valid_skill


def validate(config):
    for key in ("population", "generations", "inner_budget", "worker_timeout"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    if config["population"] < 2:
        raise ValueError("CS requires at least two parents")
    if type(config["seed"]) is not int:
        raise ValueError("seed must be an integer")
    for key in ("design_counts", "selection_counts", "test_counts"):
        counts = config[key]
        if len(counts) != len(FAMILIES) or any(type(n) is not int or n < 1 for n in counts):
            raise ValueError(f"{key} needs three positive counts in TSP, CVRP, BP order")
    if not config["sizes"] or any(type(v) is not int or v < 2 for v in config["sizes"]):
        raise ValueError("sizes must contain integers >= 2")


def datasets(config):
    data = {}
    sizes = config["sizes"]
    for split in ("design", "selection", "test"):
        by_family = {}
        for f, count in zip(FAMILIES, config[split + "_counts"], strict=True):
            instances = []
            for i in range(count):
                seed = Random(f"{config['seed']}:{split}:{f}:{i}").getrandbits(64)
                size = sizes[i % len(sizes)]
                if f == "tsp":
                    kind = ("uniform", "clustered")[(i // len(sizes)) % 2]
                    inst = benchmarks.tsp(size, seed=seed, distribution=kind)
                elif f == "cvrp":
                    inst = benchmarks.cvrp(size, seed=seed)
                else:
                    inst = benchmarks.bin_packing(size, seed=seed)
                instances.append(inst)
            by_family[f] = instances
        data[split] = by_family
    return data


def score_source(source, instances, references, execute):
    if source is None:
        return [None] * len(instances), "no valid design"
    rows = execute(source, instances)
    values = [None if "error" in row else gap(row["cost"], ref)
              for row, ref in zip(rows, references, strict=True)]
    error = next((str(row["error"]) for row in rows if "error" in row), None)
    return values, error


def evaluate_member(label, skill, operator, parents, config, data, refs, model, execute):
    sources, profiles, trials = {}, {}, {}
    for f in FAMILIES:
        def design_loss(source):
            values, error = score_source(source, data["design"][f], refs["design"][f], execute)
            if error is not None:
                raise InvalidCandidate(error)
            return fmean(values)
        run = design_heuristic(TASKS[f] + "\n" + CONTRACT, skill, budget=config["inner_budget"],
                               propose=model, evaluate=design_loss)
        sources[f] = run.best.source if run.best else None
        trials[f] = [asdict(trial) for trial in run.trials]
        profiles[f], _ = score_source(sources[f], data["selection"][f], refs["selection"][f], execute)
    return Member(label, skill, operator, parents, sources, profiles), trials


def save(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(obj, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


@contextmanager
def locked_run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Another process is using {directory}") from None
        yield


def run_search(config, directory, model, execute, model_id):
    """Resume at completed candidate boundaries. Only frozen survivors see the test split."""
    validate(config)
    with locked_run(directory):
        return _run_locked(config, directory, model, execute, model_id)


def _run_locked(config, directory, model, execute, model_id):
    data = datasets(config)
    refs = {s: {f: [reference_cost(i) for i in subset[f]] for f in FAMILIES}
            for s, subset in data.items()}
    manifest = {"version": 1, "config": config, "model": model_id, "instances": data,
                "reference_objectives": refs}
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != manifest:
            raise ValueError("Config, model, instances or references changed; use a new output directory.")
    else:
        save(manifest_path, manifest)
    population = []
    history = []
    for gen in range(config["generations"] + 1):
        candidates = []
        for slot in range(config["population"]):
            label = f"g{gen:03d}-s{slot:03d}"
            path = directory / f"{label}.json"
            rng = Random(f"{config['seed']}:operator:{gen}:{slot}")
            op, parents, prompt = proposal(population, slot, rng)
            if path.exists():
                member = Member(**json.loads(path.read_text())["member"])
                if (member.id, member.operator, member.parents) != (label, op, parents):
                    raise ValueError(f"Checkpoint lineage mismatch at {label}")
            else:
                skill = model(prompt)
                if not valid_skill(skill):
                    skill = model(f"Reformat the following skill.\n{FORMAT}\n\n{skill}")
                if not valid_skill(skill):
                    raise ValueError(f"Model returned malformed skill twice at {label}. Resume to retry.")
                member, trials = evaluate_member(label, skill, op, parents, config, data, refs, model, execute)
                save(path, {"member": asdict(member), "design_trials": trials})
            print(f"{label} {op}", flush=True)
            candidates.append(member)
        population = survivors(population + candidates, config["population"])
        history.append([m.id for m in population])
        save(directory / "survivors.json", history)
    result_path = directory / "results.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    profiles = {}
    for member in population:
        profiles[member.id] = {}
        for f in FAMILIES:
            profiles[member.id][f], _ = score_source(member.heuristics[f], data["test"][f],
                                                     refs["test"][f], execute)
    result = {"survivors": history[-1], "test_gaps": profiles, "best_of_set": report(profiles)}
    save(result_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--plan", action="store_true", help="Validate config and show budget without model calls")
    parser.add_argument("--check", action="store_true", help="Also check model settings and local worker availability")
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    validate(config)
    members = config["population"] * (config["generations"] + 1)
    print(f"{members} skill proposals, {members * len(FAMILIES) * config['inner_budget']} inner candidate "
          f"evaluations, {config['population'] * sum(config['test_counts'])} final skill-instance scores.")
    if args.plan and not args.check:
        return
    if not args.check and args.out is None:
        parser.error("specify --out for a run")
    issues = []
    try:
        model = ChatModel()
    except RuntimeError as exc:
        issues.append(str(exc))
    try:
        execute = DockerEvaluator(config["worker_image"], config["worker_timeout"])
    except RuntimeError as exc:
        issues.append(str(exc))
    if issues:
        parser.exit(1, "\n".join(issues) + "\n")
    if args.check:
        print("Model settings, Docker daemon and local worker image found. No model requests made.")
        return
    result = run_search(config, args.out, model, execute, [model.url, model.model])
    print("Final equal-weight mean gap (%):", result["best_of_set"]["mean_gap"])


if __name__ == "__main__":
    main()
