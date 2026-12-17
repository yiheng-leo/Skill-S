"""Offline diagnostic for whether skill identity matters across independent draws.

Python 3.9+ standard library only. Never executes a trained program or writes a file.
From the study directory: python3 -B identity_check.py [--all] [--json]
"""
import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
from statistics import fmean

ROOT = Path(os.environ.get("SKILL_S_RESULTS", Path(__file__).resolve().parent))
BASE = ROOT.parent / "lace-rounds-v1"
FAMILIES = ("tsp", "cvrp", "bp")
SEEDS = (701, 702, 703, 801, 802, 803)
ARCHIVE = ("initial", "joint", "native")
NEW = ("trace", "evo")
S = (0, 1, 2)
PERMS = tuple(itertools.permutations(S))
EPS = 1.e-9


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def programs(arm, seed, teams, scores):
    """Return rows ordered by skill, draw and instance. Check all 9 identities."""
    if arm in ARCHIVE:
        bank = teams[str(seed)]["texts"][arm]
    else:
        obj = read(ROOT / "trained" / arm / f"{seed}.json")
        require(obj["arm"] == arm and obj["seed"] == seed, "wrong skills file")
        bank = obj["texts"]
    require(len(bank) == 3, "need three skills")
    out = []
    for j, text in enumerate(bank):
        row = []
        for r in S:
            tag = f"lace-rounds-v1-test/{seed}/{j}/{r + 1}/{digest(text)[:24]}"
            if arm in ARCHIVE:
                require(tag == teams[str(seed)]["tags"][arm][j][r], "archived tag")
                values = scores[tag]["scores"]
            else:
                obj = read(ROOT / "readout" / arm / str(seed) / f"{j}-{r}.json")
                require(obj["tag"] == tag and obj["skill"] == digest(text), "new tag")
                values = obj["scores"]
            require(len(values) == 120 and all(math.isfinite(x) and x >= -100 for x in values),
                    "missing or invalid score")
            row.append(values)
        out.append(row)
    return out


def tied_choice(values, held):
    """Match the study's tie convention for its two-draw selector."""
    threshold = max(values) - EPS
    return fmean(held[j] for j in S if values[j] >= threshold)


def partition(block, p, q):
    # The complete program stays together. The same reassignment applies to all 40 cases.
    assignment = (S, p, q)
    bundles = [[block[assignment[r][j]][r] for r in S] for j in S]
    profiles = [[fmean(t) for t in zip(*row)] for row in bundles]
    oracle = fmean(max(t) for t in zip(*profiles))
    fixed = max(map(fmean, profiles))
    # Remove every program's family-average level before measuring case-specific variation.
    centered = []
    for row in profiles:
        avg = fmean(row)
        centered.append([v - avg for v in row])
    specialization = fmean(max(t) for t in zip(*centered))
    return oracle, fixed, oracle - fixed, specialization


def redraw(block):
    held_gain = []
    for r, a, b in ((0, 1, 2), (1, 0, 2), (2, 0, 1)):
        pairs = [[(x + y) / 2 for x, y in zip(row[a], row[b])] for row in block]
        held = [row[r] for row in block]
        stable = tied_choice([fmean(row) for row in pairs], [fmean(row) for row in held])
        per_case = fmean(tied_choice(x, y) for x, y in zip(zip(*pairs), zip(*held)))
        held_gain.append(per_case - stable)
    return fmean(held_gain)


def diagnose_block(block):
    labels = ("oracle", "fixed", "gain", "specialization")
    results = [partition(block, p, q) for p, q in itertools.product(PERMS, repeat=2)]
    observed = results[0]
    require(len(results) == 36 and PERMS[0] == S, "wrong enumeration")
    summary = {}
    for name, values, original in zip(labels, zip(*results), observed):
        null = fmean(values)
        summary[name] = original
        summary["null_" + name] = null
        summary["excess_" + name] = original - null
    # Under the null each held-out pairing is uniform given the other two draws.
    # Both selectors then have the same expected held-out performance.
    summary["redraw"] = redraw(block)
    summary["invalid"] = sum(v == -100 for row in block for draw in row for v in draw)
    return summary


def aggregate(rows):
    rows = list(rows)
    if not rows:
        return None
    data = {k: fmean(row[k] for row in rows) for k in rows[0] if k != "invalid"}
    data.update(blocks=len(rows), invalid=sum(row["invalid"] for row in rows))
    return data


def starter_control(teams, scores):
    """Three copies of a single starter versus three distinct starters.

    In each comparison use three seed IDs. Each seed supplies all three searches
    from one specified starter. Average all six mixed assignments and all three
    repeated assignments. This gives the same marginal usage to every search.
    """
    starters = {s: teams[str(s)]["texts"]["initial"] for s in SEEDS}
    require(all(x == starters[SEEDS[0]] for x in starters.values()), "starter texts differ")
    require(len(set(starters[SEEDS[0]])) == 3, "three distinct starters required")
    tags = [t for s in SEEDS for row in teams[str(s)]["tags"]["initial"] for t in row]
    require(len(tags) == len(set(tags)) == 54, "reused starter search tag")
    bank = {s: programs("initial", s, teams, scores) for s in SEEDS}
    assignments = dict(A=((0, 0, 0),), B=((1, 1, 1),), C=((2, 2, 2),), mixed=PERMS)
    rows = {}
    for triple in itertools.combinations(SEEDS, 3):
        for i, f in enumerate(FAMILIES):
            source = {s: [[v[i*40:(i+1)*40] for v in m] for m in bank[s]] for s in triple}
            row = {}
            for name, assignment in assignments.items():
                vals = []
                for order in assignment:
                    block = [source[s][j] for s, j in zip(triple, order)]
                    oracle, fixed, gain, _ = partition(block, S, S)
                    vals.append(dict(oracle=oracle, fixed=fixed, gain=gain, redraw=redraw(block),
                                     raw=fmean(v for m in block for draw in m for v in draw),
                                     invalid_rate=fmean(v == -100 for m in block for draw in m for v in draw)))
                row[name] = {k: fmean(x[k] for x in vals) for k in vals[0]}
            row["repeated"] = {k: fmean(row[m][k] for m in ("A", "B", "C")) for k in row["A"]}
            row["difference"] = {k: row["mixed"][k]-row["repeated"][k] for k in row["mixed"]}
            for k in ("raw", "invalid_rate"):
                require(abs(row["difference"][k]) < 1.e-9, "unbalanced control")
            rows[triple, f] = row

    def average(subset):
        subset = list(subset)
        return {m: {k: fmean(r[m][k] for r in subset) for k in subset[0][m]} for m in subset[0]}
    grouped = {",".join(map(str, sub)): average(rows[sub, f] for f in FAMILIES)
               for sub in itertools.combinations(SEEDS, 3)}
    return dict(total=average(rows.values()),
                by_family={family: average(r for (_, f), r in rows.items() if f == family)
                           for family in FAMILIES},
                by_seed_triple=grouped)


def evaluate(require_all=False):
    full = (ROOT / "complete.json").is_file()
    require(full or not require_all, "Wait for complete.json before requesting all four methods")
    if full:
        require(read(ROOT / "complete.json")["seeds"] == list(SEEDS), "wrong seed list")
    arms = ARCHIVE + (NEW if full else ())
    library = read(BASE / "scores.json")
    teams = read(BASE / "frozen.json")["teams"]
    cases = read(BASE / "instances.json")["cases"]
    require(library["ids"] == [x["id"] for x in cases], "case IDs mismatch")
    require([x["family"] for x in cases] == [f for f in FAMILIES for _ in range(40)],
            "wrong order of test cases")
    reference = read(BASE / "results.json")["by_seed"]
    later = read(ROOT / "results.json")["by_arm"] if full and (ROOT / "results.json").exists() else None
    rows = {}
    for arm in arms:
        out = rows[arm] = {}
        for seed in SEEDS:
            panel = programs(arm, seed, teams, library["rows"])
            for i, f in enumerate(FAMILIES):
                block = [[v[i * 40:(i + 1) * 40] for v in r] for r in panel]
                out[seed, f] = diagnose_block(block)
            avg = aggregate(out[seed, f] for f in FAMILIES)
            if arm in ARCHIVE or later is not None:
                base = (reference[str(seed)][arm] if arm in ARCHIVE
                        else later[arm][str(seed)]["result"])
                for k, field in (("gain", "within"), ("oracle", "U"), ("fixed", "fixed"),
                                 ("redraw", "redraw"), ("invalid", "invalid")):
                    require(abs(avg[k] - base[field]) < 1.e-8, f"metric mismatch: {arm} {seed} {k}")

    dropped = [key for key in rows["joint"] if any(rows[a][key]["invalid"] for a in arms)]
    answer = {"seeds": SEEDS, "complete": full, "arm_order": arms,
              "common_clean_dropped_seed_family": dropped, "methods": {}}
    for arm, table in rows.items():
        by_seed = {s: aggregate(table[s, f] for f in FAMILIES) for s in SEEDS}
        x = [d["excess_gain"] for d in by_seed.values()]
        answer["methods"][arm] = dict(
            total=aggregate(table.values()), common_clean=aggregate(r for key, r in table.items()
                                                                   if key not in dropped),
            by_seed=by_seed,
            by_family={f: aggregate(table[s, f] for s in SEEDS) for f in FAMILIES},
            by_block={f"{s}_{f}": table[s, f] for s, f in table},
            positive_seeds=sum(y > EPS for y in x),
            leave_seed_out_excess=[fmean(x[:i] + x[i + 1:]) for i in range(len(x))])
    answer["starter_control"] = starter_control(teams, library["rows"])
    return answer


def print_table(data):
    print("All six matched seeds. Reference 'initial' uses the untrained starters.")
    if not data["complete"]:
        print("New methods still in progress. Both excluded until all six paired seeds finish.")
    print("Common clean panel excludes", data["common_clean_dropped_seed_family"])
    print("method   observed  shuffled    excess  redraw  clean excess  centered excess  +seeds    LOO range")
    for a, r in data["methods"].items():
        t, clean = r["total"], r["common_clean"]
        clean_s = f"{clean['excess_gain']:+.4f}" if clean else "n/a"
        loo = r["leave_seed_out_excess"]
        print(f"{a:<9}{t['gain']:8.4f} {t['null_gain']:9.4f} {t['excess_gain']:+9.4f}"
              f" {t['redraw']:+7.4f} {clean_s:>12} {t['excess_specialization']:+16.4f}"
              f" {r['positive_seeds']:>6}  [{min(loo):+.4f}, {max(loo):+.4f}]")
        print("        family excess", " ".join(f"{f} {d['excess_gain']:+.4f}"
                                                  for f, d in r["by_family"].items()))


    print("Matched starter control. Twenty overlapping seed triples, no independent replications.")
    print("condition        oracle    fixed    gain   redraw     raw")
    for method, d in data["starter_control"]["total"].items():
        print(f"{method:<14}", " ".join(f"{d[k]:8.4f}" for k in
                                        ("oracle", "fixed", "gain", "redraw", "raw")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="require both new methods to have finished")
    parser.add_argument("--json", action="store_true", help="print machine-readable details to stdout")
    args = parser.parse_args()
    result = evaluate(args.all)
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print_table(result)
