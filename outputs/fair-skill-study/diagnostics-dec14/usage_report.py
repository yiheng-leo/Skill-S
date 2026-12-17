"""Read-only, offline budget audit. Run python3 -B usage_report.py in this folder.

No application imports. Only usage.jsonl counts successful, metered responses.
One physical receipt may be charged to several standalone comparisons. We
identify consumers from operator namespaces, training usage links and scored
readout records. Until those exist, paid calls are visible as unassigned.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import argparse
import ast
import csv
import hashlib
import io
import json
import os
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
FIELDS = ("calls", "input_tokens", "output_tokens", "tokens")
METHODS = dict(set="Skill-S", opt="SkillOpt", trace="Trace2Skill",
               evo="EvoSkill", unchanged="Unchanged starter")


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def plan(root):
    """Read outer.py's literal grid, including slices of ARMS, without execution."""
    symbols = {}
    def literal(node):
        if isinstance(node, ast.Name):
            return symbols[node.id]
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            return literal(node.value)[slice(*(literal(x) if x else None for x in
                                  (node.slice.lower, node.slice.upper, node.slice.step)))]
        if isinstance(node, (ast.List, ast.Tuple)):
            return [literal(x) for x in node.elts]
        return ast.literal_eval(node)
    for statement in ast.parse((root / "outer.py").read_text()).body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            name = getattr(statement.targets[0], "id", "")
            if name in ("SEEDS", "ARMS", "CASES"):
                symbols[name] = literal(statement.value)
    return symbols["SEEDS"], symbols["CASES"]


def read_ledger(root):
    ledger = root / "usage.jsonl"
    data = ledger.read_bytes() if ledger.exists() else b""
    # A concurrent append can have an unfinished final line. Do not hide
    # corrupt lines from a completed portion of the ledger.
    lines = data.splitlines(keepends=True)
    incomplete = False
    rows = []
    for i, line in enumerate(lines):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            if i == len(lines)-1 and not line.endswith(b"\n"):
                incomplete = True
                break
            raise
        if any(type(row[k]) is not int or row[k] < 0 for k in FIELDS[1:3]):
            raise ValueError(f"Invalid token counts at row {i+1}")
        rows.append(row)
    return rows, incomplete


def total(counter):
    return {k: counter[k] for k in FIELDS}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def build(root=HERE):
    seeds, cases = plan(root)
    if (root / "format-plan.json").exists():
        cases = [*cases, ("format",36,3,("evo",))]
    q = root / "outer"
    notes, specs, usage = [], {}, {}
    # Register even jobs which have no output yet. Unchanged readout is
    # shared across budgets for each initializer and is reported once.
    for init, b, k, arms in cases:
        for s in seeds:
            for arm in list(arms) + ["unchanged"]:
                if init=="format" and arm=="unchanged":continue
                unchanged = arm == "unchanged"
                label = init if unchanged else f"{init}-{b}-{k}"
                key = f"{s}-{label}-{arm}"
                if key in specs:
                    continue
                train = q / "frozen" / (key + ".json")
                score = q / "scores" / (key + ".json")
                protocol = f"d14-{init}-{arm}-{k}" + ("" if arm == "set" else f"-{b}")
                specs[key] = dict(experiment=label, seed=s, arm=arm, method=METHODS[arm],
                                  cap=0 if unchanged else b,
                                  chains=0 if unchanged else 1 if arm=="set" else k,
                                  exported_positions=3,
                                  train_done=train.exists(), readout_done=score.exists())
                usage[key] = dict(train=set(), readout=set(), protocol=protocol)
                if not unchanged:
                    for slot in range(1 if arm == "set" else k):
                        directory = root / "ops" / protocol / str(s) / str(slot) / "usage"
                        for p in directory.glob("*.json"):
                            item = read(p)
                            j, tag = item["charged"], item["target"]
                            if j >= b and arm == "set":  # shared prefix at B=36
                                continue
                            if not (0 <= j < b and tag.startswith(f"impl/train/{s}/{j:03d}/")):
                                raise ValueError(f"Mismatched usage link in {p}")
                            usage[key]["train"].add(tag)
                if specs[key]["readout_done"]:
                    obj, frozen = read(score), read(train)
                    expected = [f"impl/readout/{s}/{j:03d}/" + digest(frozen[j//3])[:24]
                                for j in range(9)]
                    if obj["hash"] != digest(frozen) or [r["tag"] for r in obj["rows"]] != expected:
                        raise ValueError(f"Frozen outputs disagree with {score}")
                    usage[key]["readout"].update(expected)

    receipts, partial = read_ledger(root)
    # Identify active Set extensions. Budget 72 extends the B=36 run, so
    # the prefix is attributable twice only AFTER the extension begins.
    operator_tags = defaultdict(set)
    for r in receipts:
        if r["path"].startswith("requests/ops/"):
            _, _, name, s, slot, label = r["path"].split("/", 5)
            operator_tags[name, int(s)].add((label, r["path"]))
    owners = defaultdict(set)
    for key, job in specs.items():
        records = usage[key]
        arm, s, b = job["arm"], job["seed"], job["cap"]
        ops = operator_tags[records["protocol"], s]
        if arm == "set":
            # set/SEED/NN/propose.json produces draws 2*NN and 2*NN+1.
            ops = [(label, path) for label, path in ops if int(label.split("/")[2])*2 < b]
            if b > 36 and not job["train_done"] and not any(
                    int(label.split("/")[2])*2 >= 36 for label, _ in ops):
                ops = []
                records["train"].clear()
        for _, path in ops:
            owners[path].add(key)
        for phase in ("train", "readout"):
            for tag in records[phase]:
                owners[tag].add(key)

    costs = defaultdict(Counter)
    assigned = defaultdict(lambda: defaultdict(Counter))
    sources, counts, group, phase_costs = Counter(), Counter(), defaultdict(Counter), defaultdict(Counter)
    for phase in ("pilot", "clarify", "train_heuristic", "train_operator", "readout"):
        phase_costs[phase] = Counter()
    condition = defaultdict(Counter)
    outer_receipts = Counter()
    for r in receipts:
        path = r["path"]
        counts[path] += 1
        c = Counter(calls=1, input_tokens=r["input_tokens"], output_tokens=r["output_tokens"],
                    tokens=r["input_tokens"] + r["output_tokens"])
        parts = path.split("/")
        kind, ref = parts[1], path
        if kind == "impl":
            ref = path.removeprefix("requests/").rsplit("/inner/", 1)[0]
            phase = "readout" if parts[2] == "readout" else "train_heuristic"
            outer_receipts[ref] += 1
        elif kind == "ops":
            phase = "train_operator"
        else:
            phase = kind
        experiment = "outer" if kind in ("ops", "impl") else kind
        group[experiment].update(c)
        phase_costs[phase].update(c)
        costs["grand"].update(c)
        if experiment != "outer":
            continue
        users = owners.get(ref, set())
        if not users:
            costs["unassigned"].update(c)
            sources[phase] += 1
            continue
        for label in {specs[u]["experiment"] for u in users}:
            condition[label].update(c)
        costs["assigned_once"].update(c)
        if len(users)>1:
            costs["shared_once"].update(c)
            costs["extra_attributions"].update({k: v*(len(users)-1) for k,v in c.items()})
            if len({specs[u]["arm"] for u in users}) > 1:
                costs["shared_across_methods"].update(c)
        for key in users:
            assigned[key][phase].update(c)
            assigned[key]["total"].update(c)
            if phase.startswith("train_"):
                assigned[key]["train"].update(c)
            if len(users) > 1:
                assigned[key]["shared"].update(c)

    rows = []
    for key, job in specs.items():
        corr = assigned[key]
        arm = job["arm"]
        train = usage[key]["train"]
        readout = usage[key]["readout"]
        def status(role, tags, done, started):
            if role == "train" and arm == "unchanged":
                return "not_applicable"
            if done and (not tags or any(outer_receipts[t] != 6 for t in tags) or
                    (role=="train" and arm in ("set","trace") and len(tags)!=job["cap"])):
                notes.append(f"{key} {role} needs receipt reconciliation")
                return "audit_gap"
            return "complete" if done else "incomplete" if started else "not_started"
        row = {k: v for k, v in job.items() if not k.endswith("_done")}
        row["train_status"] = status("train", train, job["train_done"], corr["train"]["calls"])
        row["readout_status"] = status("readout", readout, job["readout_done"],
                                       job["train_done"] or corr["readout"]["calls"])
        row["train_draws"] = len(train)
        row["readout_draws"] = len(readout)
        row["unexecuted_slots"] = job["cap"]-len(train) if job["train_done"] else None
        for name in ("train_heuristic", "train_operator", "train", "readout", "shared", "total"):
            row.update({name+"_"+k: v for k,v in total(corr[name]).items()})
        rows.append(row)
    if costs["assigned_once"] + costs["unassigned"] != group["outer"]:
        raise RuntimeError("Physical outer ledger did not reconcile")
    logical = Counter({k: sum(r["total_"+k] for r in rows) for k in FIELDS})
    if logical != costs["assigned_once"] + costs["extra_attributions"]:
        raise RuntimeError("Shared costs did not reconcile")
    # Matrix totals are standalone costs, including any calls a different
    # method or a shorter horizon reused. Every incomplete row stays visible.
    method_totals = {}
    for row in rows:
        agg = method_totals.setdefault(row["experiment"], {}).setdefault(
            row["arm"], dict(seeds=0, train_complete=0, readout_complete=0))
        agg["seeds"] += 1
        agg["train_complete"] += int(row["train_status"] in ("complete", "not_applicable"))
        agg["readout_complete"] += int(row["readout_status"] == "complete")
        for phase in ("train", "readout", "shared", "total"):
            bucket = agg.setdefault(phase, total(Counter()))
            for metric in FIELDS:
                bucket[metric] += row[phase + "_" + metric]
    if partial:
        notes.append("An incomplete trailing ledger entry was ignored.")
    duplicate = sum(n-1 for n in counts.values())
    if duplicate:
        notes.append(f"{duplicate} extra metered responses for repeated paths, included in totals.")
    if sources:
        notes.append("Pending or unlinked outer receipts are included in physical totals only.")
    expected = {}
    if (root / "inner-design.json").exists():
        p = read(root / "inner-design.json")
        expected["pilot"] = len(p["blocks"]) * len(p["families"]) * len(p["texts"]) * p["depth"]
    if (root / "clarify-plan.json").exists():
        p = read(root / "clarify-plan.json")
        expected["clarify"] = len(p["seeds"]) * len(p["texts"]) * len(p["reference"]) * p["N"]
    expected["words"] = 90 + 600
    check = {"pilot": "inner-done.json", "clarify": "clarify-result.json","words":"words/finished.json"}
    if (root / "examples/protocol.json").exists():
        p = read(root / "examples/protocol.json")
        expected["examples"] = len(p["seeds"]) * len(p["texts"]) * 2
        check["examples"] = "examples/summary.json"
    if (root / "learned/manifest.json").exists():
        expected["depth"] = read(root/"learned/manifest.json")["expected"]
        check["depth"] = "learned/result.json"
    if (root / "best-parent/plan.json").exists():
        p=root/"best-parent/result.json"
        expected["parent"]=read(p)["new_calls"] if p.exists() else None
        check["parent"]="best-parent/result.json"
    status = {a: ("complete" if (root / p).exists() and group[a]["calls"] == expected.get(a)
                  else "incomplete" if group[a]["calls"] else "not_started")
              for a,p in check.items()}
    status["outer"] = ("complete" if all(row["train_status"] in ("complete", "not_applicable")
        and row["readout_status"] == "complete" for row in rows) and not sources
        else "incomplete" if group["outer"]["calls"] else "not_started")
    return dict(as_of=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        last_receipt=receipts[-1]["at"] if receipts else None, status=status, expected_calls=expected,
        physical=dict(grand=total(costs["grand"]), unique_paths=len(counts), repeat_paths=duplicate,
                      by_experiment={k:total(v) for k,v in group.items()},
                      by_phase={k:total(v) for k,v in phase_costs.items()}),
        outer=dict(assigned_once=total(costs["assigned_once"]), attributed=total(logical),
                   by_condition_and_arm=method_totals,
                   unique_within_condition={k:total(v) for k,v in condition.items()}),
        shared={k:total(costs[k]) for k in ("shared_once","shared_across_methods","extra_attributions")},
        unassigned=dict(**total(costs["unassigned"]), calls_by_phase=dict(sources)),
        notes=notes, rows=rows,
        interpretation=[
            "Each metered usage.jsonl response appears once in physical.grand. Unmetered retries excluded.",
            "Per-seed rows charge the full cost to each method using a shared implementation. Do not sum as spend.",
            "Within-condition totals also overlap between conditions. Skill-S at 72 includes its 36-slot prefix.",
            "The unchanged starter has one readout per seed and initializer shared across budgets.",
            "Skill-S is one joint run. Single-chain baselines repeat one export across all three positions.",
            "Train links are written after a draw completes. Readout links appear after all nine draws.",
            "Incomplete rows are lower bounds. Unexecuted slots include cached or skipped training opportunities.",
            "Reconciliation: physical.by_experiment.outer = attributed - extra_attributions + unassigned."])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Print totals without writing files")
    args = parser.parse_args()
    data = build()
    if not args.check:
        if shutil.disk_usage(HERE).free < 40.25 * 2**30:
            raise SystemExit("Disk space low. No output written.")
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=list(data["rows"][0]))
        writer.writeheader()
        writer.writerows(data["rows"])
        for ext, value in (("csv", out.getvalue()), ("json", json.dumps(data, indent=2)+"\n")):
            with tempfile.NamedTemporaryFile("w", dir=HERE, encoding="utf-8", delete=False) as f:
                f.write(value)
            os.replace(f.name, HERE / ("usage_report."+ext))
    print(json.dumps({k:data[k] for k in ("last_receipt","status","physical","shared","unassigned","notes")},indent=2))


if __name__ == "__main__":
    main()
