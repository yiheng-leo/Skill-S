"""Summarize paired closed-tour lengths and plot the four prespecified TSP groups."""
import csv
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parent
GROUPS = [(3, 0.03), (3, 0.07), (10, 0.03), (10, 0.07)]
SCORED_RUNS = ("round1", "confirmation2", "confirmation3")
TIE = 1e-9


def winner(row, first, second):
    difference = row[first] - row[second]
    if abs(difference) < TIE:
        return "tie"
    return first if difference < 0 else second


def compare(rows, first, second):
    rows = [r for r in rows if r[first] is not None and r[second] is not None]
    counts = Counter(winner(row, first, second) for row in rows)
    gap = mean(100 * (row[first] / row[second] - 1) for row in rows) if rows else None
    return {
        "valid_pairs": len(rows),
        "wins": {name: counts[name] for name in (first, second, "tie")},
        "mean_percent_change": gap,
    }


def describe(rows, complete_pair):
    ab = compare(rows, "B", "A") if complete_pair else None
    direction = next((s for s, sign in (("A", 1), ("B", -1))
                      if ab is not None and 2 * ab["wins"][s] > len(rows)
                      and sign * ab["mean_percent_change"] > 0), None)
    return {"observations": len(rows), "B_vs_A": ab, "group_advantage": direction,
            "A_vs_C": compare(rows, "A", "C"), "B_vs_C": compare(rows, "B", "C")}


def oracle(rows):
    # Comparable across city counts: divide both skills' route lengths on each map by A's.
    relative_b = [r["B"] / r["A"] for r in rows]
    b = mean(relative_b)
    best = min(1.0, b)
    combined = mean(min(1.0, v) for v in relative_b)
    return {"A_mean_normalized": 1.0, "B_mean_normalized": b,
            "best_single": "A" if b >= 1 else "B",
            "oracle_mean_normalized": combined,
            "oracle_percent_shorter_than_best_single": 100 * (1 - combined / best)}


def summarize(rows):
    complete_pair = all(r[s] is not None for r in rows for s in "AB")
    groups = {}
    for k, sigma in GROUPS:
        matched = [row for row in rows if (row["clusters"], row["sigma"]) == (k, sigma)]
        groups[f"k{k}_s{sigma}"] = describe(matched, complete_pair)
    directions = {v["group_advantage"] for v in groups.values()}
    return {"all": describe(rows, complete_pair), "groups": groups, "complete_paired_round": complete_pair,
            "invalid_by_skill": {s: sum(r[s] is None for r in rows) for s in "ABC"},
            "between_group_crossover": {"A", "B"} <= directions if complete_pair else None,
            "oracle": oracle(rows) if complete_pair else None}


def read_round(file, expected, control):
    rows = []
    with file.open(newline="") as stream:
        for record in csv.DictReader(stream):
            key = record["id"]
            group = (int(record["clusters"]), float(record["sigma"]), int(record["n"]))
            if expected.get(key) != group:
                raise ValueError(f"{file}: unknown map or mismatched metadata: {key}")
            scores = {s: float(record[s]) if record.get(s) else None for s in "ABC"}
            if control and scores["C"] is None:
                scores["C"] = control[key]
            if control and control[key] != scores["C"]:
                raise ValueError(f"{file}: control differs from the frozen first round on {key}")
            if not all(math.isfinite(v) and v > 0 for v in scores.values() if v is not None):
                raise ValueError(f"{file}: invalid route length for {key}")
            rows.append({"id": key, "clusters": group[0], "sigma": group[1], **scores})
    if len(rows) != len(expected) or {row["id"] for row in rows} != expected.keys():
        raise ValueError(f"{file}: expected exactly one row for every map")
    return rows


def plot(rounds):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    fig, ax = plt.subplots(figsize=(8.2, 4.5), layout="constrained")
    valid = {name: r for name, r in rounds.items() if r["complete_paired_round"]}
    width = 0.72 / max(1, len(valid))
    colors = ["#206693", "#D28139", "#725491"]
    for idx, (round_id, result) in enumerate(valid.items()):
        x = [i + (idx - (len(valid) - 1) / 2) * width for i in range(len(GROUPS))]
        y = [v["B_vs_A"]["mean_percent_change"] for v in result["groups"].values()]
        ax.bar(x, y, width * 0.9, label=round_id.replace("round", "Round "), color=colors[idx])
    ax.set_xticks(range(4), [f"{k} clusters\nσ = {s:.2f}" for k, s in GROUPS])
    ax.set_ylabel("Mean per-map difference in tour length (%)")
    ax.set_title("B compared with A across four TSP map types", loc="left", weight="bold", pad=12)
    ax.axhline(0, color="#42474D", linewidth=0.9)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
    ax.grid(axis="y", color="#ddd", lw=0.5)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    if valid:
        ax.legend(frameon=False)
    caption = "Below zero: B gives shorter routes on average. Above zero: A gives shorter routes."
    for name, r in rounds.items():
        if not r["complete_paired_round"]:
            failures = ", ".join(f"{s} failed on {n}/{r['all']['observations']} maps"
                                 for s, n in r["invalid_by_skill"].items() if n)
            caption += f"\n{name.replace('round', 'Round ')} has no complete A/B comparison ({failures})."
    fig.supxlabel(caption,
                  fontsize=10, color="#37454e")
    fig.savefig(ROOT / "comparison.png", dpi=180)
    plt.close(fig)


def main():
    maps = json.loads((ROOT / "data/maps.json").read_text())
    expected = {m["id"]: (m["clusters"], m["sigma"], m["n"]) for m in maps}
    by_round = {}
    control = {}
    seen = {s: set() for s in "AB"}
    for i, folder in enumerate(SCORED_RUNS, 1):
        name = f"round{i}"
        path = ROOT / "runs" / folder / "scores.csv"
        if path.exists():
            for skill in "AB":
                receipt = json.loads((path.parent / f"{skill}.json").read_text())["completion_id"]
                if not receipt or receipt in seen[skill]:
                    raise ValueError(f"Repeated or missing completion ID: {folder}/{skill}")
                seen[skill].add(receipt)
            if not control and i != 1:
                raise ValueError("Round 1 is required for the frozen C control.")
            by_round[name] = read_round(path, expected, control)
            if i == 1:
                control = {r["id"]: r["C"] for r in by_round[name]}
    if not by_round:
        raise ValueError("No scored rounds.")
    rounds = {name: summarize(rows) for name, rows in by_round.items()}
    valid = {name: rows for name, rows in by_round.items() if rounds[name]["complete_paired_round"]}
    folders = {f"round{i}": s for i, s in enumerate(SCORED_RUNS, 1) if f"round{i}" in rounds}
    persistent_maps, persistent_groups = {}, {}
    for skill in ("A", "B"):
        wins = [{r["id"] for r in rows if winner(r, "A", "B") == skill} for rows in valid.values()]
        persistent_maps[skill] = sorted(set.intersection(*wins)) if wins else []
        wins = [{g for g, r in rounds[name]["groups"].items() if r["group_advantage"] == skill} for name in valid]
        persistent_groups[skill] = sorted(set.intersection(*wins)) if wins else []
    for name, data in rounds.items():
        data["source_folder"] = folders[name]
    result = {"rounds": rounds, "source_folders": folders, "scored_round_count": len(rounds),
              "valid_paired_rounds": list(valid), "valid_paired_round_count": len(valid),
              "pooled_map_rounds": summarize([r for rows in valid.values() for r in rows]) if valid else None,
              "maps_won_in_every_valid_paired_round": persistent_maps,
              "groups_favoring_skill_in_every_valid_paired_round": persistent_groups,
              "same_group_crossover_in_three_rounds": all(persistent_groups.values()) if len(valid) == 3 else None}
    (ROOT / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    plot(rounds)


if __name__ == "__main__":
    main()
