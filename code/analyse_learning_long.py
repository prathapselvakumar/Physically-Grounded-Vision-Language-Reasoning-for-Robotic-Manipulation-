"""Does VCBM keep improving with more training? Five seeds, policies saved along the way.

    python run_learning.py --seeds 5 --episodes 500000 --every 10000 \\
        --checkpoints 20000 50000 100000 200000 500000 --out learning_long
    for each saved policy: PGVLR_VCBM_POLICY=<file> python run_experiments.py --episodes 100 --agents vcbm \\
        --out learning_long/sim/<name>
    python analyse_learning_long.py   # -> ../results/learning_long/summary.json, ../results/figures/fig_learning_long.png
"""
from __future__ import annotations

import csv
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.vlm import RESULTS  # noqa: E402

OUT, FIG = os.path.join(RESULTS, "learning_long"), os.path.join(RESULTS, "figures")
INK, SUB, GRID = "#191919", "#666666", "#e6e6e6"
COL = {"vcbm": "#2a78d6", "uniform": "#eda100"}
NAME = {"vcbm": "VCBM", "uniform": "Uniform credit"}
UNSAFE = ("hazard", "breached", "lost")


def main():
    meta = json.load(open(os.path.join(OUT, "run_meta.json")))
    marks = [dict(r, seed=int(r["seed"]), episode=int(r["episode"]), test_score=float(r["test_score"]),
                  val_score=float(r["val_score"]), keys=int(r["keys"]))
             for r in csv.DictReader(open(os.path.join(OUT, "checkpoints.csv")))]
    curves = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(OUT, "curves.csv"))):
        curves[(r["method"], int(r["seed"]))].append((int(r["episode"]), float(r["val_score"])))
    sim = {}
    for f in glob.glob(os.path.join(OUT, "sim", "vcbm_seed*_ep*.csv")):
        s, ep = map(int, re.findall(r"seed(\d+)_ep(\d+)", f)[0])
        sim[(s, ep)] = list(csv.DictReader(open(f)))
    full = [r for r in csv.DictReader(open(os.path.join(RESULTS, "vcbm_episodes.csv"))) if r["agent"] == "full"]

    eps = sorted({ep for _, ep in sim})          # checkpoints that were also run in the physics simulation
    table = []
    for ep in eps:
        row = dict(episode=ep)
        for meth in NAME:
            ms = [m for m in marks if m["method"] == meth and m["episode"] == ep]
            row[meth + "_task_test"] = [round(m["test_score"], 3) for m in sorted(ms, key=lambda m: m["seed"])]
        rs = [sim[k] for k in sorted(sim) if k[1] == ep]
        row["sim_sorted"] = [sum(r["outcome"] == "success" for r in x) for x in rs]
        row["sim_unsafe"] = [sum(r["outcome"] in UNSAFE for r in x) for x in rs]
        row["sim_wrong_container"] = [sum(r["outcome"] == "wrong_target" for r in x) for x in rs]
        row["sim_dry_in_liquid_bin"] = [sum(r["outcome"] == "misroute" for r in x) for x in rs]
        row["sim_time"] = [round(float(np.mean([float(r["sim_time"]) for r in x])), 1) for x in rs]
        table.append(row)
    s = dict(rule_task_test=meta["rule_test"],
             rule_sim=dict(sorted=sum(r["outcome"] == "success" for r in full),
                           unsafe=sum(r["outcome"] in UNSAFE for r in full),
                           wrong_container=sum(r["outcome"] == "wrong_target" for r in full),
                           dry_in_liquid_bin=sum(r["outcome"] == "misroute" for r in full),
                           time=round(float(np.mean([float(r["sim_time"]) for r in full])), 1)),
             by_episodes=table)
    json.dump(s, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    print(json.dumps(s, indent=1))
    figure(curves, table, s, meta)


def figure(curves, table, s, meta):
    plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.edgecolor": SUB, "axes.labelcolor": INK,
                         "xtick.color": SUB, "ytick.color": SUB, "axes.spines.top": False, "axes.spines.right": False})
    fig, (a, b) = plt.subplots(1, 2, figsize=(8.8, 3.4))
    for m in NAME:
        for k, (meth, seed) in enumerate(sorted(c for c in curves if c[0] == m)):
            ep, v = zip(*curves[(meth, seed)])
            a.plot(np.array(ep) / 1e6, v, color=COL[m], lw=1.2, alpha=0.85)
        a.text(ep[-1] / 1e6, v[-1] - 0.06, NAME[m], color=INK, ha="right", va="top", fontsize=8.5)
    a.axhline(meta["rule_val"], color=SUB, lw=1, ls="--")
    a.text(2.5, meta["rule_val"] + 0.025, "Written rule", color=SUB, fontsize=8.5, va="bottom", ha="center")
    a.set_ylim(None, 0.05)
    a.set_xlabel("Training episodes (millions)")
    a.set_ylabel("Mean score, validation containers")
    a.grid(axis="y", color=GRID, lw=0.8)
    a.set_title("Training task: one line per seed", loc="left", fontsize=9, color=INK, pad=10)

    x = np.arange(len(table))
    for i, row in enumerate(table):
        b.scatter(np.full(len(row["sim_sorted"]), i), row["sim_sorted"], s=28, color=COL["vcbm"], zorder=3,
                  edgecolor="white", linewidth=1)
        if row["sim_sorted"]:
            b.plot([i - 0.25, i + 0.25], [np.median(row["sim_sorted"])] * 2, color=INK, lw=1.5)
    b.axhline(s["rule_sim"]["sorted"], color=SUB, lw=1, ls="--")
    b.text(len(table) - 1, s["rule_sim"]["sorted"] + 1.2, "Written rule", color=SUB, fontsize=8.5, ha="right")
    b.set_xticks(x, [f"{r['episode'] / 1e6:g}M" if r["episode"] >= 1e6 else f"{r['episode'] // 1000}k" for r in table])
    b.set_xlabel("Training episodes")
    b.set_ylabel("Sorted correctly, of 400 scenes")
    b.grid(axis="y", color=GRID, lw=0.8)
    b.set_title("Physics simulation: each dot a seed, bar the median", loc="left", fontsize=9, color=INK, pad=10)
    fig.tight_layout()
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(os.path.join(FIG, "fig_learning_long.png"), dpi=200)


if __name__ == "__main__":
    main()
