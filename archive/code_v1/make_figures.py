"""Figures for the proposal and slides, from ../results/episodes.csv and the sensor model."""
from __future__ import annotations

import csv
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.scene import CATEGORIES, ObjectSpec  # noqa: E402
from pgvlr.sensing import ElectroTactileFingertip, taxel_heights  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
FIG = os.path.join(RESULTS, "figures")
INK, SUB, GRID = "#191919", "#666666", "#e6e6e6"
AGENT_COL = {"open_loop": "#257de0", "retry": "#00b894", "haptic": "#6a4ce2", "grounded": "#f47230"}
AGENT_LAB = {"open_loop": "Open-loop VLM", "retry": "VLM + retry", "haptic": "VLM + haptics",
             "grounded": "VLM + haptics +\nelectro-tactile"}
CAT_LAB = {"sample_bottle": "Plastic bottle", "glass_jar": "Glass jar", "sealed_canister": "Steel canister",
           "shielded_pot": "Lead pot"}
OUT_COL = {"Success": "#257de0", "Wrong bin": "#f2a600", "Dropped / lost": "#ec4647",
           "Container breached": "#6a4ce2", "Safe stop (escalated)": "#9a9a9a"}

plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.edgecolor": SUB, "axes.labelcolor": INK,
                     "xtick.color": SUB, "ytick.color": SUB, "axes.spines.top": False, "axes.spines.right": False})


def load():
    rows = list(csv.DictReader(open(os.path.join(RESULTS, "episodes.csv"))))
    for r in rows:
        for k in ("success", "damaged", "escalated", "debris", "anomaly"):
            r[k] = r[k] == "True"
        for k in ("mass", "fill", "sim_time", "slips", "regrasps", "drops"):
            r[k] = float(r[k])
        r["final_bin"] = r["final_bin"] or None
    return rows


def outcome(r):
    if r["success"]:
        return "Success"
    if r["damaged"]:
        return "Container breached"
    if r["escalated"]:
        return "Safe stop (escalated)"
    if r["final_bin"] is None:
        return "Dropped / lost"
    return "Wrong bin"


def fig_outcomes(rows):
    agents = list(AGENT_COL)
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    for i, a in enumerate(agents):
        rs = [r for r in rows if r["agent"] == a]
        left = 0
        for o, c in OUT_COL.items():
            v = sum(outcome(r) == o for r in rs) / len(rs) * 100
            if v <= 0:
                continue
            ax.barh(i, v - 0.4, left=left, color=c, height=0.62, edgecolor="white", linewidth=0)
            if v >= 6:
                ax.text(left + v / 2, i, f"{v:.0f}%", ha="center", va="center", fontsize=8.5,
                        color="white" if o in ("Success", "Container breached", "Dropped / lost") else INK)
            left += v
    ax.set_yticks(range(len(agents)))
    ax.set_yticklabels([AGENT_LAB[a].replace("\n", " ") for a in agents], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of episodes (%)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in OUT_COL.values()]
    ax.legend(handles, OUT_COL.keys(), ncol=5, fontsize=7.5, frameon=False, loc="lower left",
              bbox_to_anchor=(-0.02, 1.0), handlelength=1, columnspacing=1)
    n = len(rows) // len(agents)
    ax.set_title(f"Episode outcomes by agent (n = {n} per agent, same scenes for every agent)",
                 loc="left", fontsize=10, color=INK, pad=24)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig_outcomes.png"), dpi=200)
    plt.close(fig)


def fig_by_category(rows):
    cats, agents = list(CATEGORIES), list(AGENT_COL)
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    w = 0.19
    for j, a in enumerate(agents):
        vals = [np.mean([r["success"] for r in rows if r["agent"] == a and r["category"] == c]) * 100 for c in cats]
        xs = np.arange(len(cats)) + (j - 1.5) * (w + 0.015)
        ax.bar(xs, vals, width=w, color=AGENT_COL[a], label=AGENT_LAB[a].replace("\n", " "))
        if a == "grounded":
            for x, v in zip(xs, vals):
                ax.text(x, v + 1.5, f"{v:.0f}", ha="center", fontsize=7.5, color=INK)
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([CAT_LAB[c] for c in cats], color=INK)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Success rate (%)")
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.legend(ncol=4, fontsize=7.5, frameon=False, loc="lower left", bbox_to_anchor=(-0.02, 1.0), handlelength=1)
    ax.set_title("Success rate by container type", loc="left", fontsize=10, color=INK, pad=22)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig_by_category.png"), dpi=200)
    plt.close(fig)


def fig_electro(rows):
    """(a) taxel profiles through plastic vs steel; (b) liquid signatures; (c) fill estimate vs truth."""
    rng = np.random.default_rng(7)
    tip = ElectroTactileFingertip(rng)
    edges = taxel_heights()
    centres = (edges[:-1] + edges[1:]) / 2
    liq_col = {"oil": "#f2a600", "solvent": "#00b894", "water": "#257de0", "sludge": "#6a4ce2"}
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.3), gridspec_kw=dict(width_ratios=[1.1, 1, 1]))

    ax = axs[0]
    for liq, c in liq_col.items():
        o = ObjectSpec("x", "sample_bottle", "", (0, 0, 0, 0), "plastic", (0, 0), 0.08, liq, 0.6, 0.4, 30)
        rd = tip.read(o, True)
        ax.plot(rd.cap, centres, "-o", color=c, ms=4, lw=1.6, label=f"{liq}, plastic wall")
    o = ObjectSpec("x", "sealed_canister", "", (0, 0, 0, 0), "steel", (0, 0), 0.4, "water", 0.6, 0.4, 80)
    rd = tip.read(o, True)
    ax.plot(rd.cap, centres, "--s", color=SUB, ms=4, lw=1.4, label="water, steel wall")
    ax.axhline(0.6, color=SUB, lw=0.8, ls=":")
    ax.text(1.02, 0.61, "true level", fontsize=7.5, color=SUB, va="bottom", ha="right")
    ax.set_xlabel("Capacitance shift (normalised)")
    ax.set_ylabel("Taxel height (fraction of container)")
    ax.set_xlim(-0.08, 1.05)
    ax.legend(fontsize=7, frameon=True, framealpha=0.92, edgecolor="none", loc="upper right")
    ax.set_title("a  Taxel column = level gauge;\n    steel wall shields the field", loc="left", fontsize=9.5, color=INK)

    ax = axs[1]
    for liq, c in liq_col.items():
        pts = []
        for _ in range(60):
            o = ObjectSpec("x", "sample_bottle", "", (0, 0, 0, 0), "plastic", (0, 0), 0.08, liq,
                           float(rng.uniform(0.3, 0.95)), 0.4, 30)
            rd = tip.read(o, True)
            full = rd.cap > 0.6 * rd.cap.max()
            pts.append((rd.cap[full].mean(), rd.loss[full].mean()))
        pts = np.array(pts)
        ax.scatter(pts[:, 0], pts[:, 1], s=14, color=c, alpha=0.75, edgecolor="white", linewidth=0.4)
        ax.text(pts[:, 0].mean(), pts[:, 1].mean() + 0.09, liq, color=INK, fontsize=8, ha="center")
    ax.set_xlabel("Capacitance shift (permittivity)")
    ax.set_ylabel("Loss channel (conductivity)")
    ax.set_xlim(0, 1.1)
    ax.set_ylim(-0.1, 1.15)
    ax.set_title("b  Liquid identity from\n    permittivity and loss", loc="left", fontsize=9.5, color=INK)

    ax = axs[2]
    g = [r for r in rows if r["agent"] == "grounded" and r["category"] in ("sample_bottle", "glass_jar")
         and r["liquid"] != "empty" and r["fill_est"] not in ("", None)]
    t = np.array([r["fill"] for r in g])
    e = np.array([float(r["fill_est"]) for r in g])
    ax.plot([0, 1], [0, 1], color=SUB, lw=0.8, ls=":")
    ax.scatter(t, e, s=12, color="#257de0", alpha=0.7, edgecolor="white", linewidth=0.4)
    ax.axhline(edges[-1], color=SUB, lw=0.7, ls="--")
    ax.text(0.02, edges[-1] + 0.015, "top of sensing band", fontsize=7, color=SUB)
    mae = np.mean(np.abs(t - e)[t < edges[-1]])
    ax.text(0.98, 0.04, f"MAE {mae * 100:.1f}% of height\n(within sensing band)", ha="right", fontsize=8, color=INK)
    ax.set_xlabel("True fill level")
    ax.set_ylabel("Estimated fill level")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_title(f"c  Fill estimate in closed-loop\n    episodes (n = {len(g)})", loc="left", fontsize=9.5, color=INK)
    for a in axs:
        a.grid(color=GRID, lw=0.6)
        a.set_axisbelow(True)
    fig.text(0.01, 0.005, "Panels a and b: simulated first-order sensor model. Panel c: grounded agent in simulation.",
             fontsize=7, color=SUB)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(FIG, "fig_electro.png"), dpi=200)
    plt.close(fig)


def fig_slips(rows):
    cats = ["sample_bottle", "glass_jar", "sealed_canister", "shielded_pot"]
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    w = 0.36
    for j, a in enumerate(["haptic", "grounded"]):
        v = [np.mean([r["slips"] for r in rows if r["agent"] == a and r["category"] == c]) for c in cats]
        xs = np.arange(len(cats)) + (j - 0.5) * (w + 0.02)
        ax.bar(xs, v, width=w, color=AGENT_COL[a], label=AGENT_LAB[a].replace("\n", " "))
        for x, y in zip(xs, v):
            ax.text(x, y + 0.02, f"{y:.2f}", ha="center", fontsize=7.5, color=INK)
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([CAT_LAB[c] for c in cats], color=INK)
    ax.set_ylabel("Slip events per episode")
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.legend(fontsize=7.5, frameon=False, loc="upper right")
    ax.set_title("Incipient slips before a secure grasp", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig_slips.png"), dpi=200)
    plt.close(fig)


def main():
    os.makedirs(FIG, exist_ok=True)
    rows = load()
    fig_outcomes(rows)
    fig_by_category(rows)
    fig_electro(rows)
    fig_slips(rows)
    # compact table for the documents
    s = json.load(open(os.path.join(RESULTS, "summary.json")))
    slips = {a: {c: float(np.mean([r["slips"] for r in rows if r["agent"] == a and r["category"] == c]))
                 for c in CATEGORIES} for a in AGENT_COL}
    s["slips_per_episode"] = slips
    json.dump(s, open(os.path.join(RESULTS, "summary.json"), "w"), indent=2)
    print("figures written to", os.path.abspath(FIG))


if __name__ == "__main__":
    main()
