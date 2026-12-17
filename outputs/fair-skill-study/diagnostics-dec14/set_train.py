"""Single-start Skill-S Full. Calling run() is the only way to request training.

Budget = 2 independent evaluations per proposed skill, including the starter.
Slots 01 and 02 each edit the same unmodified starter. They are charged even
on a rejected edit. A round then consumes 3 new skills x 2 evaluations.
At 36 read g5.json; at 72 read g11.json. Larger budgets extend the same run.
The harness owns all network access, deterministic scoring and request caching.
"""
import fcntl
from hashlib import sha256
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
import shutil
from statistics import fmean
import sys
from types import FunctionType, SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import mechanism
import forward_skill as prior
import paired_train as alg
from assess import digest, read, write
from stable_choice import swapped
import numpy as np

F = ("tsp", "cvrp", "bp")
SLOTS = {"LR": ((1, 0), (3, 0), (5, 0)), "SYN": ((1, 1), (4, 1), (5, 2))}
GOAL = {
    "LR": "Change one decision in A to help with its likely weak cases. Name which decision in reason. Leave the rest intact.",
    "SYN": "Explain the difference between stronger A and weaker B in reason. Infer a structural cause of their differences, including when B might win. Design a new decision informed by this comparison. It need not copy or switch between the parents.",
}


def _guard(folder):
    if (folder / "STOP").exists() or (HERE / "STOP").exists() or shutil.disk_usage(HERE).free < 40.25 * 2**30:
        raise RuntimeError("Paused Skill-S because of STOP or low disk")


def _data(team):
    # Always use the new run's scores, never forward_skill.obs (the old archive).
    return np.asarray([m["observations"] for m in team], dtype=float)


def _bind(fn, **overrides):
    # Reuse the frozen target, author and selection code without changing shared
    # module globals. Other methods may be running on other threads.
    return FunctionType(fn.__code__, dict(fn.__globals__, **overrides), fn.__name__,
                        fn.__defaults__, fn.__closure__)


_operators = SimpleNamespace(data=_data, target=_bind(prior.target, data=_data))
_author = _bind(mechanism.author, prior=_operators)
_merit = _bind(prior.merit, data=_data, swapped=swapped)
_rank = _bind(prior.rank, data=_data, merit=_merit)
_choose = _bind(prior.choose, rank=_rank)


def _select(pool):
    # Original selector exhaustively ranks unique trios. If fewer than three
    # distinct texts exist, use already-evaluated duplicates as explicit fillers.
    core = list(_choose(pool))
    ids = {m["id"] for m in core}
    fillers = [m for m in pool if m["id"] not in ids][:3-len(core)]
    if len(core) + len(fillers) != 3:
        raise ValueError("Missing candidate slots")
    return core + fillers, core, fillers


def _ranks(a):
    diff = a[:, None, :] - a[None, :, :]
    return 1 + (diff > 1e-9).sum(0) + .5 * ((np.abs(diff) <= 1e-9).sum(0) - 1)


def _lace(h, tag, seed, op, generation, slot, old):
    # lace-rounds-v1/study.py::lace using the current in-memory candidates.
    # Schedule repeats every five rounds; parent draws use the actual round.
    ranks = _ranks(_data(old)[:, :, :84].mean(1))
    av = ranks.mean(1)
    key = ["lace-rounds-v1", "parents", seed, op, generation, slot]
    rng = np.random.default_rng(int(digest(key)[:13], 16))

    def draw(w):
        return int(rng.choice(len(w), p=w/w.sum()))

    ids = [draw(1/av)]
    if op == "SYN":
        v = av.copy()
        v[ids[0]] = 0
        ids = sorted(ids + [draw(v)], key=av.__getitem__)
    msg = ["Interfaces provided separately:\n" + "\n".join(h.evaluation.TASKS.values()),
           h.evaluation.CONTRACT, GOAL[op],
           "Use A as the edit base. A whole-range replacement is allowed. The result must stand alone for a new agent who will see only one interface.",
           "Mean design rank out of 3 (1 best, ties share rank): " +
           ", ".join(f"{c} = {av[i]:.3f}" for c, i in zip("ABC", ids))]
    if op == "SYN":
        i, k = ids
        w, l = int((ranks[i] < ranks[k]).sum()), int((ranks[k] < ranks[i]).sum())
        msg += [f"84 design cases: A wins {w}, B wins {l}, ties {84-w-l}.",
                "B for comparison:\n" + old[k]["skill"]]
    parent = old[ids[0]]["skill"]
    msg += ["A to edit:\n" + _number(parent), "Return your reason and changes as JSON."]
    raw = h.llm(tag+"/propose", "\n\n".join(msg), system=mechanism.SYSTEM,
                temperature=.45, max_tokens=950)
    return op, [old[i]["id"] for i in ids], mechanism.parse(raw, parent)


def _number(doc):
    return "\n".join(f"{i} | {line}" for i, line in enumerate(doc.splitlines(), 1))


def _grow(h, tag, base, index):
    op = "LS" if index == 1 else "CS"
    goal = ("Local search. Preserve the starter's guiding idea. Make the decisions operational. "
            "Resolve a practical ambiguity or refine one computation. Specify the observable inputs, "
            "a bounded calculation, the tie rule and a fallback."
            if op == "LS" else
            "Complementary search. Find a concrete situation where the starter's usual decision "
            "could perform poorly. Choose a different action in that situation. State the observable "
            "trigger, the computation and which decision to keep elsewhere.")
    lines = [goal, "Each new agent sees one of these interfaces:\n" + "\n".join(h.evaluation.TASKS.values()),
             h.evaluation.CONTRACT, "Two independent implementations of the same starting text. "
             "Scores are relative to a reference, higher is better. -100 means invalid.\n" +
             alg.observations(base)]
    for j, f in enumerate(F):
        rows = h.CASES["design"]
        weak = sorted(range(j, 84, 3), key=base["robust_d"].__getitem__)[:2]
        lines.append(f+" low design cases (group, scores of both searches):\n" +
                     "\n".join(f"{rows[k]['group']}  {base['observations'][0][k]:+.2f}, "
                               f"{base['observations'][1][k]:+.2f}" for k in weak))
    lines += ["The full revised document must contain 350 to 4400 characters. "
              "You may replace the entire numbered text in one edit. Keep the new skill reusable.",
              "Starting text to edit:\n" + _number(base["skill"]), "Return the edits as JSON."]
    raw = h.llm(tag+"/propose", "\n\n".join(lines), system=mechanism.SYSTEM,
                temperature=.45, max_tokens=950)
    return op, [base["id"]], mechanism.parse(raw, base["skill"])


def _candidate(h, tag, seed, starter, i, previous, members):
    generation, j = divmod(i, 3)
    if i == 0:
        return "initial", [], starter
    if generation == 0:
        return _grow(h, tag, members[0], i)
    turn = 1 + (generation-1) % 5
    for op, slots in SLOTS.items():
        if (turn, j) in slots:
            return _lace(h, tag, seed, op, generation, j, previous)
    return _author(h, tag, turn, j, previous)


def _evaluate(h, folder, tag, i, op, parents, text):
    tags = [tag+"/a", tag+"/b"]
    evaluations = []
    for key in tags:
        _guard(folder)
        rec = h.evaluate(key, text)
        if rec["skill"] != text or len(rec["design"]) != 84 or len(rec["selection"]) != 36:
            raise ValueError("Unexpected Skill-S evaluator record")
        if not all(isfinite(v) for v in rec["design"]+rec["selection"]):
            raise ValueError("Nonfinite evaluation scores")
        evaluations.append(dict(rec, mode=rec.get("mode", "sequential")))
    m = alg.member(h, evaluations, tags, f"s{i+1:02d}", text, op, parents)
    m.update(slot=i, observations=[r["design"]+r["selection"] for r in evaluations],
             cache_tags=[r.get("cache_tag", r.get("tag", t)) for r, t in zip(evaluations, tags)],
             proposal_tag=tag+"/propose" if i else None)
    # Only these prefixes are used by the original LS prompt.
    m["examples"] = {f: [src[:1600] for src in examples] for f, examples in m["examples"].items()}
    return m


def _snapshot(g, old, new):
    team, core, fillers = _select(old+new)
    scores = _data(core)
    fields = ("id", "slot", "operator", "parents", "tags", "cache_tags", "proposal_tag",
              "skill", "individual", "duplicate_of")
    return dict(generation=g, budget=6*(g+1), ids=[m["id"] for m in team],
                texts=[m["skill"] for m in team], filler_ids=[m["id"] for m in fillers],
                distinct_count=len(core), merit=float(_merit(core)),
                design=float(scores.mean(1)[:, :84].max(0).mean()),
                selection=float(scores.mean(1)[:, 84:].max(0).mean()),
                invalid=int((scores == -100).sum()),
                members=[{k: m[k] for k in fields} for m in new])


def _config(h, seed, starter):
    for stage, n in (("design", 84), ("selection", 36)):
        rows = h.CASES[stage]
        if len(rows) != n or any(c["family"] != F[j%3] for j, c in enumerate(rows)):
            raise ValueError("Expected 28 design and 12 selection instances per problem, interleaved")
    if not isinstance(starter, str) or not starter.strip() or len(starter) > 4400:
        raise ValueError("Invalid single starter")
    files = ("mechanism.py", "paired_train.py", "skills_train.py", "forward_skill.py", "stable_choice.py")
    return dict(seed=seed, starter_sha=digest(starter), data_sha=digest(h.CASES),
                interface_sha=digest([h.evaluation.TASKS, h.evaluation.CONTRACT]),
                run_key=str(getattr(h, "run_key", getattr(h, "run_id", ""))),
                model=str(getattr(h, "MODEL", "")), runner_sha=sha256(Path(__file__).read_bytes()).hexdigest(),
                dependencies={name: sha256((ROOT/name).read_bytes()).hexdigest() for name in files})


def run(harness, seed, starter, folder, budget):
    """Return the three retained texts at budget 36 or 72. Resume in the same folder."""
    if budget not in (36, 72) or type(seed) is not int:
        raise ValueError("Use an integer seed and a budget of 36 or 72")
    folder = Path(folder)
    _guard(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cfg = _config(harness, seed, starter)
    path = folder / "state.json"
    with (folder / "set.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = read(path) if path.exists() else dict(config=cfg, members=[], rounds=[])
        if state["config"] != cfg:
            raise ValueError("Set run inputs changed, select a separate output folder")
        if not path.exists():
            write(path, state)
        members, rounds = state["members"], state["rounds"]
        for g in range(budget//6):
            idx = g*3
            by_id = {m["id"]: m for m in members[:idx]}
            old = [by_id[mid] for mid in rounds[g-1]["ids"]] if g else []
            for i in range(max(idx, len(members)), idx+3):
                _guard(folder)
                tag = f"set/{seed}/{i:02d}"
                op, parents, text = _candidate(harness, tag, seed, starter, i, old, members)
                m = _evaluate(harness, folder, tag, i, op, parents, text)
                m["duplicate_of"] = next((v["id"] for v in members if v["skill"] == text), None)
                members.append(m)
                write(path, state)
            step = _snapshot(g, old, members[idx:idx+3])
            if g >= len(rounds):
                rounds.append(step)
                write(path, state)
            elif rounds[g] != step:
                raise ValueError("Inconsistent Skill-S checkpoint")
            dest = folder / f"g{g}.json"
            if dest.exists() and read(dest) != step:
                raise ValueError("Conflicting generation file")
            if not dest.exists():
                write(dest, step)
        return list(rounds[budget//6-1]["texts"])
