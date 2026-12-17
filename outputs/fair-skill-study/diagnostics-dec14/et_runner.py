"""Common-starter, one-chain baselines for the diagnostic study.

The supplied folder identifies ONE run. Pass a new folder for an independent
run; a retry in the same folder reuses the same request and evaluation IDs.
The harness is the only model/scoring interface. See the original adapters'
evo_notes.md and trace_notes.md for differences from the published methods.

Budget B counts evaluation opportunities, never generations or API calls.
EvoSkill uses 1 starter and B-1 mutations (11, 23, 35, 71 at B=12,24,36,72).
Sample 2 cases per family per mutation and reshuffle every 14 mutations.
Identical programs reuse scores and invalid proposals consume their slot.
Trace2Skill +Combined uses B//4 candidate checks, the rest frozen rollouts:
9+3, 18+6, 27+9, 54+18. Each chain has a single patch pool. Reduce more
than 32 patches hierarchically, sharing intermediate reductions. Only
the last merge is independently repeated per candidate. Keep the starter
if no valid candidate beats its mean. No test scores are read here.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
from statistics import fmean
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "dec14-comparison"
REPOS = {"evo": "EvoSkill", "trace": "Trace2Skill"}
FAMILIES = ("tsp", "cvrp", "bp")


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _write(path, obj):
    # The harness already owns every model receipt and score. Keep only the
    # current adapter log and lineage, atomically replacing progress files.
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        try:
            json.dump(obj, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.replace(f.name, path)
        except BaseException:
            Path(f.name).unlink(missing_ok=True)
            raise


def _adapter(arm):
    # A private module per chain keeps budget settings isolated across threads.
    file = BASE / (arm + "_adapter.py")
    if hashlib.sha256(file.read_bytes()).hexdigest() != json.loads(
            (BASE / "manifest.json").read_text())["files"][file.name]:
        raise ValueError("Changed baseline adapter: " + file.name)
    spec = importlib.util.spec_from_file_location(arm + "_diagnostic", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _short_trace(row, arm):
    # Full evaluator record remains untouched. Passing two drafts to the
    # analyst costs no extra evaluations. Keep the first and the retained
    # draft, or the strongest later draft when the first was retained.
    trials, selected, shown = {}, {}, {}
    for i, family in enumerate(FAMILIES):
        full = row["trials"][family]
        if len(full) < 2:
            raise ValueError("Trace evidence requires at least two drafts")
        winner = row["selected"][family]
        best = next(t for t in full if t["iteration"] == winner)
        if best["design"] != row["design"][i::3]:
            raise ValueError("Mismatched retained draft")
        later = best if best is not full[0] else max(full[1:], key=lambda t: (
            -sum(v == -100 for v in t["design"]), fmean(t["design"])))
        trials[family] = [full[0], later]
        shown[family] = [full[0]["iteration"], later["iteration"]]
        selected[family] = shown[family].index(winner) + 1 if arm == "trace" else winner
    return dict(row, trials=trials, selected=selected), shown


class _Context:
    def __init__(self, harness, arm, seed, slot, starter, folder, budget, module):
        self.harness, self.arm, self.seed, self.slot = harness, arm, seed, slot
        self.start, self.folder, self.budget = starter, Path(folder).resolve(), budget
        self.repo = Path(os.environ.get("SKILL_S_REFERENCES",
                         str(Path(__file__).resolve().parents[3] / 'references'))) / REPOS[arm]
        self.design = harness.CASES["design"]
        self.tasks = {k: harness.evaluation.TASKS[k] + "\n" + harness.evaluation.CONTRACT
                      for k in FAMILIES}
        if len(self.design) != 84 or any(c["family"] != FAMILIES[i % 3]
                                        for i, c in enumerate(self.design)):
            raise ValueError("Expected 28 interleaved design cases per family")
        self.folder.mkdir(parents=True, exist_ok=True)
        self.log, self.asks = [], []
        self.check()
        config = dict(arm=arm, seed=seed, slot=slot, budget=budget, starter=_hash(starter),
                      panel=_hash(harness.CASES), tasks=_hash(self.tasks), upstream=module.REVISION,
                      model=str(getattr(harness, "MODEL", "")),
                      runner=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      run_key=str(getattr(harness, "run_key", getattr(harness, "run_id", ""))),
                      folder=os.path.relpath(self.folder, ROOT))
        self.prefix = f"diagnostics-dec14/et/{arm}/{seed}/{slot}/{_hash(config)[:24]}"
        config["prefix"] = self.prefix
        path = self.folder / "et-config.json"
        if path.exists():
            if json.loads(path.read_text()) != config:
                raise ValueError("Chain configuration changed, use another run folder")
        else:
            if (self.folder / "final.json").exists():
                raise ValueError("Unexpected existing chain output")
            _write(path, config)

    def check(self):
        if shutil.disk_usage(self.folder).free < 40 * 2**30 or (
                self.folder / "STOP").exists() or (Path(__file__).parent / "STOP").exists():
            raise RuntimeError("Paused due to disk space or STOP")

    def save(self, label, obj):
        if not re.fullmatch("[A-Za-z0-9_-]+", label):
            raise ValueError("Unsafe chain label")
        _write(self.folder / (label + ".json"), obj)

    def add(self, row):
        if len(self.log) >= self.budget:
            raise ValueError("Exceeded chain budget")
        self.log.append(row)
        self.save("events", dict(slots=self.log, requests=self.asks))

    def skip(self, reason):
        self.add(dict(skipped=reason))

    def ask(self, label, prompt, system="Return only the requested response.",
            temperature=0.3, max_tokens=1800):
        self.check()
        if not re.fullmatch("[A-Za-z0-9_-]+", label) or label in self.asks:
            raise ValueError("Unsafe or repeated request label")
        self.asks.append(label)
        return self.harness.llm(self.prefix + "/ops/" + label, prompt, system=system,
                                temperature=temperature, max_tokens=max_tokens)

    def evaluate(self, skill):
        self.check()
        i = len(self.log)
        if i >= self.budget or not 0 < len(skill) <= 9000 or (i == 0 and skill != self.start):
            raise ValueError("Invalid skill, starter or evaluation budget")
        tag = self.prefix + (f"/eval{i:03d}" if i else "/initial")
        row = self.harness.evaluate(tag, skill)
        if (row["tag"] != tag or row["skill"] != skill or
                len(row["selection"]) != 36 or len(row["design"]) != 84):
            raise ValueError("Incompatible evaluation record")
        short, shown = _short_trace(row, self.arm)
        self.add(dict(tag=tag, cache_tag=row.get("cache_tag", tag), sha=_hash(skill), design=fmean(row["design"]),
                      selection=fmean(row["selection"]), shown=shown, retained=row["selected"]))
        return short


def _evo(ctx, module):
    # Preserve the original adapter's first epoch, including the shuffled
    # order. Its old batch generator yielded empty batches after turn 14.
    original = module._batches
    module.STEPS = 14

    def batches(c):
        from types import SimpleNamespace
        for epoch, start in enumerate(range(0, c.budget - 1, 14)):
            seed = c.seed if epoch == 0 else f"{c.seed}/epoch{epoch}"
            proxy = SimpleNamespace(seed=seed, slot=c.slot, design=c.design)
            for j, batch in enumerate(original(proxy)):
                if start + j >= c.budget - 1:
                    return
                yield batch
    module._batches = batches
    return module.train(ctx)


def _trace(ctx, module):
    # The baseline already implements all validation, filtering and final
    # selection. Extend it only at the patch consolidation boundary. The
    # original note's 32-item limit still applies to EVERY model call.
    module.N_MERGES = ctx.budget // 4
    module.N_ROLLOUTS = ctx.budget - module.N_MERGES
    module.MAX_REPAIRS = 2 * module.N_ROLLOUTS
    fan_in = module.MERGE_BATCH
    if 3 * module.N_ROLLOUTS <= fan_in:
        return module.train(ctx)
    module.MERGE_BATCH = 3 * module.N_ROLLOUTS  # allow collecting the whole pool
    templates = module._prompts(ctx.repo)
    folder = f"{templates['folder']}\n### SKILL.md\n## Guidance\n{ctx.start}"
    ask = ctx.ask
    reduction = {}

    def message(items):
        if len(items) > fan_in:
            raise ValueError("Too many patches in a merge")
        return "\n".join([folder, templates["header"].format(patch_count=len(items)),
                          templates["intro"], *(module._dump(p) for p in items)])

    def reduce_pool(items, system):
        lineage = []
        level = 0
        while len(items) > fan_in:
            level += 1
            next_items = []
            for i in range(0, len(items), fan_in):
                chunk = items[i:i+fan_in]
                if len(chunk) == 1:
                    next_items.extend(chunk)
                    continue
                available = {p["trace"] for p in chunk}
                label = f"reduce-{level}-{i//fan_in}"
                prompt = message(chunk)
                for attempt in range(2):
                    text = ask(label + ("-repair" if attempt else ""), prompt,
                               system=system, temperature=0.5, max_tokens=1800)
                    try:
                        obj = module._object(text)
                        patch, _ = module._operation(obj, ctx.start, merged=True)
                        support = obj.get("support")
                        if not isinstance(support, list) or not support or not all(
                                isinstance(k, str) and k in available for k in support):
                            raise ValueError("Cite trace IDs from this batch")
                    except (ValueError, RecursionError) as exc:
                        if attempt:
                            raise ValueError("Invalid intermediate merge, no patches dropped") from exc
                        prompt += "\nPrevious format or evidence error: " + str(exc)[:200]
                        continue
                    # Use an original ID so the upstream adapter's citation
                    # checks remain valid. Expand these aliases in the audit.
                    alias = support[0]
                    next_items.append(dict(trace=alias, source="combined", **patch))
                    lineage.append(dict(label=label, alias=alias, inputs=sorted(available),
                                        support=support, patch=patch))
                    break
            items = next_items
        ctx.save("trace-reductions", lineage)
        return message(items)

    def hierarchical(label, prompt, **kw):
        if label.startswith("merge-"):
            if not reduction:
                state = json.loads((ctx.folder / "trace-history.json").read_text())
                pool = [dict(trace=t["id"], source=t["role"], **t["patch"])
                        for t in state["traces"] if t["status"] == "included"]
                if len(pool) > fan_in:
                    reduction["source"] = prompt
                    reduction["target"] = reduce_pool(pool, kw["system"])
                else:
                    reduction["small"] = True
            if "target" in reduction:
                if not prompt.startswith(reduction["source"]):
                    raise ValueError("Unexpected merge prompt")
                prompt = reduction["target"] + prompt[len(reduction["source"]):]
        return ask(label, prompt, **kw)
    ctx.ask = hierarchical
    return module.train(ctx)


def run(harness, arm, seed, slot, starter, folder, budget):
    """Train one chain and return its selected mixed-task skill text."""
    if (arm not in REPOS or type(budget) is not int or budget < 4 or
            not isinstance(starter, str) or not starter.strip() or
            not all(re.fullmatch(r"[A-Za-z0-9_-]+", str(x)) for x in (seed, slot))):
        raise ValueError("Expected evo/trace, safe seed and slot, one starter and B >= 4")
    module = _adapter(arm)
    ctx = _Context(harness, arm, seed, slot, starter, folder, budget, module)
    path = ctx.folder / "final.json"
    if path.exists():
        return json.loads(path.read_text())["text"]
    text = (_evo if arm == "evo" else _trace)(ctx, module)
    if len(ctx.log) != budget or not any(r.get("sha") == _hash(text) for r in ctx.log):
        raise ValueError("Incomplete chain or unscored export")
    ctx.save("final", dict(text=text, log=ctx.log, asks=ctx.asks, prefix=ctx.prefix,
                           revision=module.REVISION, starter=_hash(starter), budget=budget))
    return text
