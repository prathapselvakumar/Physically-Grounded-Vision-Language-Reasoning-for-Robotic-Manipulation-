"""Confidence intervals and paired tests reported in the README, from ../results/episodes.csv.

    python analyse_results.py

Success rates get Wilson 95% intervals. Agents share seeds, so they are compared
pairwise with an exact McNemar test and a Wald 95% interval on the paired difference.
"""
import csv
import math
import os
from collections import Counter

import numpy as np

CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "episodes.csv")
CATS = ["sample_bottle", "glass_jar", "sealed_canister", "shielded_pot"]


def outcome(r):
    if r["success"] == "True":
        return "success"
    if r["damaged"] == "True":
        return "breached"
    if r["escalated"] == "True":
        return "safe stop"
    return "wrong bin" if r["final_bin"] else "lost"


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{k}/{n} = {100 * p:.1f}% [{100 * (c - h):.1f}, {100 * (c + h):.1f}]"


def paired(a, b):
    """Success of b against a on the same (category, seed) episodes."""
    diff = np.array([(b[k]["success"] == "True") - (a[k]["success"] == "True") for k in a], float)
    up, down = int((diff > 0).sum()), int((diff < 0).sum())
    n = up + down
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n) if n else 1.0
    se = diff.std(ddof=1) / math.sqrt(len(diff))
    return (f"{100 * diff.mean():+.2f} points [{100 * (diff.mean() - 1.96 * se):.1f}, "
            f"{100 * (diff.mean() + 1.96 * se):.1f}], gained {up}, lost {down}, McNemar p = {p:.2g}")


def main():
    with open(CSV) as f:
        rows = list(csv.DictReader(f))
    ag = {a: {(r["category"], r["seed"]): r for r in rows if r["agent"] == a}
          for a in ("open_loop", "retry", "haptic", "grounded")}
    for a, d in ag.items():
        print(f"\n{a}: {wilson(sum(outcome(r) == 'success' for r in d.values()), len(d))}")
        for c in CATS:
            o = Counter(outcome(r) for r in d.values() if r["category"] == c)
            print(f"  {c:16s} {wilson(o['success'], sum(o.values()))}  {dict(o)}")
        wrong = [r for r in d.values() if outcome(r) == "wrong bin"]
        print(f"  wrong bin: {sum(r['correct_bin'] == 'liquid_bin' for r in wrong)} liquid sent as solid, "
              f"{sum(r['correct_bin'] == 'solid_drum' for r in wrong)} solid sent as liquid")
    print("\nPaired differences in success")
    for a, b in (("open_loop", "retry"), ("open_loop", "haptic"), ("haptic", "grounded"), ("open_loop", "grounded")):
        print(f"  {a} -> {b}: {paired(ag[a], ag[b])}")
    for name, cs in (("plastic and glass", CATS[:2]), ("steel and lead", CATS[2:])):
        sub = [{k: r for k, r in ag[a].items() if k[0] in cs} for a in ("haptic", "grounded")]
        print(f"  haptic -> grounded, {name}: {paired(*sub)}")
    g = [r for r in ag["grounded"].values() if r["category"] in CATS[:2]]
    print("\nElectro-tactile estimates (grounded, plastic and glass)")
    print("  liquid identity", wilson(sum(r["liquid_est"] == r["liquid"] for r in g), len(g)),
          dict(Counter(f"{r['liquid']} read as {r['liquid_est']}" for r in g if r["liquid"] != r["liquid_est"])))
    e = [abs(float(r["fill_est"]) - float(r["fill"])) for r in g if r["liquid"] != "empty"]
    print(f"  fill error: mean {np.mean(e):.4f}, max {max(e):.3f}, n = {len(e)}")
    for hid in ("True", "False"):
        s = [r for r in g if r["debris"] == hid]
        print(f"  hidden fragment {hid}: flagged {wilson(sum(r['anomaly'] == 'True' for r in s), len(s))}, mass MAE "
              f"{np.mean([abs(float(r['mass_pred']) - float(r['mass'])) for r in s]):.3f} kg")


if __name__ == "__main__":
    main()
