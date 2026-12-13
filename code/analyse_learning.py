"""Summarise the learning experiment and draw its figure.

    python analyse_learning.py      # -> ../results/learning/summary.json, ../results/figures/fig_learning.png
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter, defaultdict
from math import erf, sqrt

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.vlm import RESULTS  # noqa: E402

OUT, FIG = os.path.join(RESULTS, "learning"), os.path.join(RESULTS, "figures")
INK, SUB, GRID = "#191919", "#666666", "#e6e6e6"
COL = {"vcbm": "#2a78d6", "uniform": "#eda100"}
NAME = {"vcbm": "VCBM", "uniform": "Uniform credit"}
WITHIN = 0.10          # "reached the rule": validation score within this of the written rule's


def mann_whitney(x, y):
    """Two-sided Mann-Whitney U, normal approximation with tie correction (as in arXiv:2610.24032)."""
    allv = np.concatenate([x, y])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    n1, n2 = len(x), len(y)
    u1 = ranks[:n1].sum() - n1 * (n1 + 1) / 2
    u = min(u1, n1 * n2 - u1)
    _, counts = np.unique(allv, return_counts=True)
    n = n1 + n2
    sd = sqrt(n1 * n2 / 12 * ((n + 1) - (counts ** 3 - counts).sum() / (n * (n - 1))))
    z = (u - n1 * n2 / 2) / sd if sd > 0 else 0.0
    p = 2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2))))
    return dict(U=float(u), z=float(z), p=float(p), r=float(1 - 2 * u / (n1 * n2)))


def main():
    meta = json.load(open(os.path.join(OUT, "run_meta.json")))
    budget = meta["args"]["episodes"]
    curves = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(OUT, "curves.csv"))):
        curves[(r["method"], int(r["seed"]))].append((int(r["episode"]), float(r["val_score"])))
    tests = [dict(r, test_score=float(r["test_score"]), outcomes=json.loads(r["outcomes"]), keys=int(r["keys"]),
                  roles=json.loads(r["roles"])) for r in csv.DictReader(open(os.path.join(OUT, "test.csv")))]
    target = meta["rule_val"] - WITHIN
    s = dict(rule=dict(val=meta["rule_val"], test=meta["rule_test"], outcomes=meta["rule_test_out"]),
             reach_target=target, budget=budget, methods={})
    reach = {}
    for m in NAME:
        rs = [t for t in tests if t["method"] == m]
        eps = []
        for t in rs:
            hit = [ep for ep, v in curves[(m, int(t["seed"]))] if v >= target]
            eps.append(hit[0] if hit else np.nan)
        reach[m] = np.array(eps, float)
        sc = np.array([t["test_score"] for t in rs])
        tot = Counter()
        for t in rs:
            tot.update(t["outcomes"])
        n = len(rs)
        s["methods"][m] = dict(
            seeds=n, test_mean=float(sc.mean()), test_median=float(np.median(sc)),
            test_iqr=[float(np.percentile(sc, 25)), float(np.percentile(sc, 75))],
            seeds_at_least_rule=int((sc >= meta["rule_test"]).sum()),
            per_seed_outcomes={k: v / n for k, v in sorted(tot.items())},
            reached=int(np.isfinite(reach[m]).sum()),
            episodes_to_reach=dict(mean=float(np.nanmean(reach[m])) if np.isfinite(reach[m]).any() else None,
                                   median=float(np.nanmedian(reach[m])) if np.isfinite(reach[m]).any() else None,
                                   min=float(np.nanmin(reach[m])) if np.isfinite(reach[m]).any() else None,
                                   max=float(np.nanmax(reach[m])) if np.isfinite(reach[m]).any() else None),
            table_keys=float(np.mean([t["keys"] for t in rs])))
        if m == "vcbm":
            exact = sum(t["roles"] == meta["true_roles"] for t in rs)
            per = {c: sum(t["roles"][i] == meta["true_roles"][i] for t in rs)
                   for i, c in enumerate(meta["components"])}
            s["methods"][m]["roles_exact"] = exact
            s["methods"][m]["roles_per_component"] = per
    sv = np.array([t["test_score"] for t in tests if t["method"] == "vcbm"])
    su = np.array([t["test_score"] for t in tests if t["method"] == "uniform"])
    s["test_score_vcbm_vs_uniform"] = mann_whitney(sv, su)
    # runs that never reach the target are ranked last (censored at the budget)
    s["episodes_vcbm_vs_uniform"] = mann_whitney(np.nan_to_num(reach["vcbm"], nan=budget + 1),
                                                 np.nan_to_num(reach["uniform"], nan=budget + 1))
    json.dump(s, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    print(json.dumps(s, indent=1))
    figure(curves, tests, meta)


def figure(curves, tests, meta):
    plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.edgecolor": SUB, "axes.labelcolor": INK,
                         "xtick.color": SUB, "ytick.color": SUB, "axes.spines.top": False, "axes.spines.right": False})
    fig, (a, b) = plt.subplots(1, 2, figsize=(8.8, 3.4), gridspec_kw=dict(width_ratios=[1.35, 1]))
    for m in NAME:
        seeds = sorted({k[1] for k in curves if k[0] == m})
        ep = np.array([e for e, _ in curves[(m, seeds[0])]])
        v = np.array([[x for _, x in curves[(m, s)]] for s in seeds])
        lo, med, hi = np.percentile(v, [25, 50, 75], axis=0)
        a.fill_between(ep, lo, hi, color=COL[m], alpha=0.18, lw=0)
        a.plot(ep, med, color=COL[m], lw=2)
        a.text(ep[-1], med[-1] - 0.06, NAME[m], color=INK, ha="right", va="top", fontsize=8.5)
    a.axhline(meta["rule_val"], color=SUB, lw=1, ls="--")
    a.text(ep[len(ep) // 2], meta["rule_val"] + 0.025, "Written rule", color=SUB, fontsize=8.5, va="bottom", ha="center")
    a.set_ylim(None, 0.05)
    a.set_xlabel("Training episodes")
    a.set_ylabel("Mean score, validation containers")
    a.grid(axis="y", color=GRID, lw=0.8)
    a.set_title("Score while learning (median and middle half of 20 seeds)", loc="left", fontsize=9, color=INK, pad=10)

    parts = (("Correct bin", ("success", "success+frag"), "#2a78d6"), ("Handed to operator", ("handover",), "#c3c2b7"),
             ("Dry waste in liquid bin", ("misroute", "misroute+frag"), "#eda100"),
             ("Liquid in solid drum", ("hazard", "hazard+frag"), "#e34948"))
    rows = [("Written rule", [meta["rule_test_out"]])] + [
        (NAME[m], [t["outcomes"] for t in tests if t["method"] == m]) for m in NAME]
    for i, (lab, outs) in enumerate(rows):
        left = 0.0
        for _, keys, col in parts:
            v = 100 * np.mean([sum(o.get(k, 0) for k in keys) for o in outs]) / 400
            if v > 0:
                b.barh(i, max(v - 0.35, 0.2), left=left, color=col, height=0.6)
                if v >= 5:
                    b.text(left + v / 2, i, f"{v:.0f}", ha="center", va="center", fontsize=8.5,
                           color=INK if col in ("#c3c2b7", "#eda100") else "white")
                left += v
    b.set_yticks(range(len(rows)), [r[0] for r in rows], color=INK)
    b.set_ylim(len(rows) - 0.5, -0.5)
    b.set_xlim(0, 100)
    b.set_xlabel("% of 400 unseen test scenes (real VLM answers)")
    b.spines["left"].set_visible(False)
    b.tick_params(axis="y", length=0)
    b.set_title("Outcomes after 20,000 episodes (mean of 20 seeds)", loc="left", fontsize=9, color=INK)
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for *_, c in parts], [p[0] for p in parts], ncol=4, fontsize=8,
               frameon=False, loc="lower right", bbox_to_anchor=(0.99, -0.01), handlelength=1, columnspacing=1.2)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(os.path.join(FIG, "fig_learning.png"), dpi=200)


if __name__ == "__main__":
    main()
