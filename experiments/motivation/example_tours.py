"""Plot representative round-1 routes on maps with persistent paired A/B wins.

Run analyze.py after scoring all planned rounds, then run this script in the
experiment folder. Each example is nearest its winner's median round-1 benefit
among maps that skill won in every round with complete A/B results. Map ID breaks ties.
"""
import csv
import json
import math
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


ROOT = Path(__file__).resolve().parent
COLORS = {"A": "#246389", "B": "#a24924"}


def select(maps, scores, persistent):
    examples = {}
    for winner, other in (("A", "B"), ("B", "A")):
        gains = {
            key: 100 * (1 - scores[key][winner] / scores[key][other])
            for key in persistent[winner]
        }
        if not gains:
            examples[winner] = {"persistent_wins": 0, "id": None}
            continue
        typical = median(gains.values())
        key = min(gains, key=lambda k: (abs(gains[k] - typical), k))
        m = maps[key]
        examples[winner] = {
            "id": key, "persistent_wins": len(gains), "n": m["n"],
            "clusters": m["clusters"], "sigma": m["sigma"],
            "median_round1_percent_shorter": typical,
            "round1_percent_shorter": gains[key], "round1_distances": scores[key],
        }
    return examples


def draw_route(ax, m, actions, distance, skill):
    if sorted(actions) != list(range(1, m["n"])):
        raise ValueError(f'{skill} / {m["id"]}: incomplete route')
    points = m["coordinates"]
    tour = [points[i] for i in [0, *actions, 0]]
    actual = sum(math.dist(a, b) for a, b in zip(tour, tour[1:]))
    if not math.isclose(distance, actual):
        raise ValueError(f'{skill} / {m["id"]}: tour length differs from scores.csv')
    x, y = zip(*tour)
    ax.plot(x, y, lw=1.05, color=COLORS[skill], zorder=1)
    ax.scatter(x[:-1], y[:-1], s=10, facecolor=COLORS[skill],
               edgecolor="white", linewidth=0.4, zorder=2)
    ax.scatter(*points[0], s=54, marker="s", facecolor="white",
               edgecolor="#1d2934", lw=1.4, zorder=3)
    ax.set(aspect="equal", xlim=(-0.02, 1.02), ylim=(-0.02, 1.02),
           xticks=[], yticks=[])
    for spine in ax.spines.values():
        spine.set_edgecolor("#d9dfe4")
    ax.set_title(f"Skill {skill}   ·   length {distance:.3f}", color=COLORS[skill],
                 loc="left", fontsize=11, fontweight="bold", pad=5)


def plot(examples, maps, tours, rounds):
    selected = [(s, e) for s, e in examples.items() if e["id"] is not None]
    nrows = len(selected)
    fig = plt.figure(figsize=(8, max(2.9, 1.7 + 4.25 * nrows)), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.09, w_pad=0.06)
    fig.suptitle("Examples of actual TSP routes", x=0.015, ha="left",
                 fontsize=19, fontweight="bold")
    grid = fig.add_gridspec(nrows + 1, 1, height_ratios=[4] * nrows + [0.55])
    for row, (winner, e) in enumerate(selected):
        subfig = fig.add_subfigure(grid[row, 0])
        label = (f'{e["id"]}   ·   {e["n"]} cities   ·   '
                 f'Skill {winner} shorter by {e["round1_percent_shorter"]:.1f}% in round 1')
        subfig.suptitle(label, x=0.015, ha="left", fontsize=12, fontweight="bold")
        subfig.supxlabel(f'Round-1 city-order control (C) length   {e["round1_distances"]["C"]:.3f}',
                         x=0.5, ha="center", fontsize=9, color="#475762")
        for skill, ax in zip(("A", "B"), subfig.subplots(1, 2)):
            key = e["id"]
            draw_route(ax, maps[key], tours[skill][key], e["round1_distances"][skill], skill)
    footer = fig.add_subplot(grid[-1, 0])
    footer.axis("off")
    missing = [s for s, e in examples.items() if e["id"] is None]
    note = (f"Candidates are maps won in both valid A/B rounds." if rounds == 2 else
            f"Candidates are maps won in all {rounds} valid A/B rounds.")
    note += (" "
            "Each example is closest to its winner’s median round-1 gain.")
    if missing:
        note += "\nNo qualifying map for skill " + " or ".join(missing) + "."
    footer.text(0, 0.05, note, fontsize=8.5, color="#475762", va="bottom",
                transform=footer.transAxes, wrap=True)
    start = Line2D([], [], ls="", marker="s", mfc="white", mec="#1d2934", markersize=6)
    footer.legend([start], ["Shared start and end city"], loc="upper left",
                  borderaxespad=0, frameon=False, fontsize=9, handlelength=0.85)
    fig.savefig(ROOT / "examples.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    summary = json.loads((ROOT / "summary.json").read_text())
    maps = {m["id"]: m for m in json.loads((ROOT / "data/maps.json").read_text())}
    first = ROOT / "runs/round1"
    with (first / "scores.csv").open(newline="") as stream:
        scores = {row["id"]: {s: float(row[s]) for s in ("A", "B", "C")}
                  for row in csv.DictReader(stream)}
    tours = json.loads((first / "tours.json").read_text())
    examples = select(maps, scores, summary["maps_won_in_every_valid_paired_round"])
    rounds = summary["valid_paired_round_count"]
    plot(examples, maps, tours, rounds)
    report = {
        "plotted_round": 1, "valid_paired_round_count": rounds,
        "selection_rule": __doc__.strip(), "benefit_formula": "100 * (1 - winner / other)",
        "examples": examples,
    }
    (ROOT / "examples.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
