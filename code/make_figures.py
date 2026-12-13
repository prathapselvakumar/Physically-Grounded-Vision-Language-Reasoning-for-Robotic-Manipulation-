"""Figures for the README, proposal and slides, from ../results/*.csv and the sensor model."""
from __future__ import annotations

import os
import sys
from dataclasses import replace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyse_results import SEE, load  # noqa: E402
from pgvlr.scene import CONTENTS, PAD_HALF_H, ObjectSpec, sample_scene  # noqa: E402
from pgvlr.sensing import N_TAXELS, TAXEL_H, ContentsFingertip  # noqa: E402
from pgvlr.vlm import RESULTS  # noqa: E402

FIG = os.path.join(RESULTS, "figures")
INK, SUB, GRID = "#191919", "#666666", "#e6e6e6"
LABEL = {"always_liquid": "Always liquid bin", "open_loop": "VLM, no feedback", "retry": "VLM + retry", "touch": "Touch only",
         "touch_vlm": "VLM + touch", "fingertip": "Touch + fingertip", "believe_act": "Believes, must act (50%)",
         "check_act": "Checks, must act (50%)", "check_strict": "Checks, must act (5%)", "believe": "Believes, may hand over",
         "target_only": "VLM picks only, may hand over", "full": "Checks, may hand over", "vcbm": "Learned with VCBM",
         "full_slosh": "Checks + shake, may hand over", "vcbm_slosh": "Learned with VCBM + shake",
         "vcbm_raw": "VCBM learns the senses (4 bands)", "vcbm_raw8": "VCBM learns the senses (8 bands)"}
# robots run separately on the same 400 scenes, each in its own file
EXTRA = {"slosh.csv": ("full_slosh", "vcbm_slosh"), "raw.csv": ("vcbm_raw",), "raw8.csv": ("vcbm_raw8",)}


def extra_rows():
    return [r for f, names in EXTRA.items() if os.path.exists(os.path.join(RESULTS, f))
            for r in load(f) if r["agent"] in names]
PARTS = {"Correct bin": (("success",), "#2a78d6"), "Handed to operator": (("handover",), "#c3c2b7"),
         "Dry waste in liquid bin": (("misroute",), "#eda100"), "Liquid in solid drum": (("hazard",), "#e34948"),
         "Dropped or breached": (("lost", "breached"), "#4a3aa7"), "Wrong container": (("wrong_target",), "#1baf7a"),
         "Not lifted": (("not_lifted",), "#7a7970")}
CATS = {"sample_bottle": "Plastic bottle", "glass_jar": "Glass jar", "sealed_canister": "Steel canister", "shielded_pot": "Lead pot"}
plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.edgecolor": SUB, "axes.labelcolor": INK, "xtick.color": SUB,
                     "ytick.color": SUB, "axes.spines.top": False, "axes.spines.right": False})


def stacked(ax, groups):
    for i, rs in enumerate(groups):
        left = 0.0
        for lab, (outs, col) in PARTS.items():
            v = 100 * np.mean([r["outcome"] in outs for r in rs])
            if v > 0:
                ax.barh(i, max(v - 0.35, 0.2), left=left, color=col, height=0.64)
                if v >= 4:
                    ax.text(left + v / 2, i, f"{v:.0f}", ha="center", va="center", fontsize=8.5,
                            color=INK if col in ("#c3c2b7", "#eda100", "#1baf7a") else "white")
                left += v
    ax.set_ylim(len(groups) - 0.5, -0.5)
    ax.set_xlim(0, 100)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def legend(fig, y):
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for _, c in PARTS.values()], PARTS, ncol=7, fontsize=8, frameon=False,
               loc="upper left", bbox_to_anchor=(0.005, y), handlelength=1, columnspacing=1.2)


def fig_outcomes(rows):
    rows = rows + extra_rows()
    show = [a for a in LABEL if any(r["agent"] == a for r in rows)]
    n = len([r for r in rows if r["agent"] == show[0]])
    fig, ax = plt.subplots(figsize=(8.8, 1.2 + 0.26 * len(show)))
    stacked(ax, [[r for r in rows if r["agent"] == a] for a in show])
    ax.set_yticks(range(len(show)), [LABEL[a] for a in show], color=INK)
    ax.set_xlabel("Share of scenes (%)")
    fig.suptitle(f"What happened to the container, by robot ({n} simulated scenes each)", x=0.01, ha="left", fontsize=10.5, color=INK)
    legend(fig, 0.94)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    fig.savefig(os.path.join(FIG, "fig_outcomes.png"), dpi=200)
    plt.close(fig)


def fig_by_category(rows):
    show = ["open_loop", "retry", "touch_vlm", "fingertip", "full"]
    fig, axs = plt.subplots(1, 4, figsize=(11, 2.7), sharey=True)
    for ax, (c, lab) in zip(axs, CATS.items()):
        stacked(ax, [[r for r in rows if r["agent"] == a and r["category"] == c] for a in show])
        ax.set_title(lab, loc="left", fontsize=9.5, color=INK)
        ax.set_xlabel("Share of scenes (%)")
    axs[0].set_yticks(range(len(show)), [LABEL[a] for a in show], color=INK)

    legend(fig, 1.0)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(os.path.join(FIG, "fig_by_category.png"), dpi=200)
    plt.close(fig)


def fig_sensing(rows):
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.5), gridspec_kw=dict(width_ratios=[1.05, 1, 1.1]))
    rng = np.random.default_rng(0)
    base = sample_scene(rng, "sample_bottle").objects[0]

    def profile(category, contents):
        o = replace(base, category=category, wall_t=0.002, contents=contents, fill=0.45, debris_mass=0.0, wet_outside=False)
        zs, caps = [], []
        for z in (0.025, 0.061, 0.097, 0.128):
            rd = ContentsFingertip(np.random.default_rng(3)).read(o, z)
            zs += list(z - PAD_HALF_H + TAXEL_H * (np.arange(N_TAXELS) + 0.5))
            caps += list(rd.cap[:, 1])
        i = np.argsort(zs)
        return np.array(caps)[i], 1000 * np.array(zs)[i]
    ax = axs[0]
    for (cat, con, lab), col, ls in zip((("sample_bottle", "oil", "oil in plastic"), ("sample_bottle", "water", "water in plastic"), ("sealed_canister", "water", "water in steel")),
                                         ("#eda100", "#2a78d6", SUB), ("-", "-", "--")):
        x, y = profile(cat, con)
        ax.plot(x, y, ls, color=col, lw=1.8, marker="o", ms=3.5, label=lab)
    ax.axhline(5 + 0.45 * 140, color=SUB, lw=0.8, ls=":")
    ax.text(ax.get_xlim()[1], 5 + 0.45 * 140 + 2, "true level", fontsize=8, color=SUB, ha="right")
    ax.set(xlabel="Capacitance at 1 MHz (fF)", ylabel="Height above bench (mm)")
    ax.legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.3, 0.92))
    ax.set_title("a  Reading along the wall.\n    Steel hides the contents.", loc="left", fontsize=9.5, color=INK)

    g = [r for r in rows if r["agent"] == "fingertip" and r["category"] in SEE and r["contents_est"]]
    wet = [r for r in g if r["liquid"]]
    ax = axs[1]
    ax.plot([0, 100], [0, 100], color=SUB, lw=0.8, ls=":")
    ax.scatter([100 * r["fill"] for r in wet], [100 * r["fill_est"] for r in wet], s=16, color="#2a78d6", alpha=0.75, edgecolor="white", linewidth=0.4)
    ax.set(xlabel="True fill (%)", ylabel="Estimated fill (%)", xlim=(0, 100), ylim=(0, 100))
    ax.set_title(f"b  Fill estimate, liquid scenes\n    in plastic or glass (n = {len(wet)})", loc="left", fontsize=9.5, color=INK)

    ax = axs[2]
    names = list(CONTENTS)
    M = np.array([[sum(r["contents"] == t and r["contents_est"] == e for r in g) for e in names] for t in names])
    P = M / np.maximum(M.sum(1, keepdims=True), 1)
    ax.imshow(P, cmap="Blues", vmin=0, vmax=1.15, aspect="auto")
    for i in range(len(names)):
        for j in range(len(names)):
            if M[i, j]:
                ax.text(j, i, M[i, j], ha="center", va="center", fontsize=8.5, color="white" if P[i, j] > 0.6 else INK)
    ax.axhline(2.5, color=INK, lw=0.8)
    ax.axvline(2.5, color=INK, lw=0.8)
    ax.set_xticks(range(len(names)), names, rotation=35, ha="right")
    ax.set_yticks(range(len(names)), names)
    ax.set(xlabel="Read as", ylabel="Truly")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("c  Contents read as, plastic or glass.\n    Lines separate dry from liquid.", loc="left", fontsize=9.5, color=INK)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.text(0.01, 0.01, "Simulated sensor. Panel a: container 45% full. Panels b and c: fingertip robot without the vision-language model.", fontsize=7.5, color=SUB)
    fig.savefig(os.path.join(FIG, "fig_sensing.png"), dpi=200)
    plt.close(fig)


def fig_sweep():
    sw = load("sweep.csv")
    ks = sorted({r["nuisance"] for r in sw})
    fig, ax = plt.subplots(figsize=(5.2, 3))
    for lab, col, outs in (("Correct bin", "#2a78d6", ("success",)), ("Handed to operator", "#8f8e86", ("handover",)),
                           ("Hazard, loss or breach", "#e34948", ("hazard", "lost", "breached"))):
        y = [100 * np.mean([r["outcome"] in outs for r in sw if r["nuisance"] == k and r["category"] in SEE]) for k in ks]
        ax.plot(ks, y, "-o", color=col, lw=2, ms=6, label=lab)
    ax.set(xlabel="Fingertip imperfection (1 = assumed level)", ylabel="Share of scenes (%)", ylim=(0, 100))
    ax.set_xticks(ks)
    ax.yaxis.grid(True, color=GRID)
    ax.legend(fontsize=8, frameon=False)
    ax.set_title("A worse fingertip: plastic and glass scenes", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig_sweep.png"), dpi=200)
    plt.close(fig)


def fig_slosh():
    """The slosh test: the same 400 scenes, with and without shaking the container (results/slosh.csv)."""
    rows = load("slosh.csv") + [r for r in extra_rows() if r["agent"] in ("vcbm_raw", "vcbm_raw8")]
    show = {"full": "Rule, no shake", "full_slosh": "Rule + shake", "vcbm_slosh": "VCBM + shake",
            "vcbm_raw": "VCBM senses, 4 bands", "vcbm_raw8": "VCBM senses, 8 bands"}
    show = {a: v for a, v in show.items() if any(r["agent"] == a for r in rows)}
    panels = {"all": "All containers", **CATS}
    fig, axs = plt.subplots(1, 5, figsize=(12.5, 2.5 + 0.3 * len(show)), sharey=True)
    for ax, (c, lab) in zip(axs, panels.items()):
        stacked(ax, [[r for r in rows if r["agent"] == a and c in ("all", r["category"])] for a in show])
        n = sum(1 for r in rows if r["agent"] == "full" and c in ("all", r["category"]))
        ax.set_title(f"{lab} ({n})", loc="left", fontsize=9.5, color=INK)
        ax.set_xlabel("Share of scenes (%)")
    axs[0].set_yticks(range(len(show)), show.values(), color=INK)
    fig.suptitle("Shaking the lifted container: what happened, by container type (same simulated scenes for each robot)",
                 x=0.01, y=0.985, ha="left", fontsize=10.5, color=INK)
    legend(fig, 0.915)
    fig.subplots_adjust(left=0.115, right=0.99, top=0.76, bottom=0.14, wspace=0.12)
    fig.savefig(os.path.join(FIG, "fig_slosh.png"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(FIG, exist_ok=True)
    eps = load("episodes.csv")
    fig_outcomes(eps)
    fig_by_category(eps)
    fig_sensing(eps)
    if os.path.exists(os.path.join(RESULTS, "sweep.csv")):
        fig_sweep()
    if os.path.exists(os.path.join(RESULTS, "slosh.csv")):
        fig_slosh()
    print("figures in", os.path.abspath(FIG))
