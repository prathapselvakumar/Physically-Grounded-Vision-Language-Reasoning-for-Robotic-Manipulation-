"""Record one episode per agent on the same scene: annotated GIF, key frames, sensor traces.

    python run_demo.py --category sample_bottle --seed 1323
    python run_demo.py --category sample_bottle --seed 1799 --tag anomaly --agents haptic grounded

Outputs go to ../results/demo_<tag>/.
"""
from __future__ import annotations

import argparse
import os
import sys
import textwrap

import imageio.v2 as imageio
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.agents import AGENTS  # noqa: E402
from pgvlr.env import GloveboxEnv  # noqa: E402
from pgvlr.scene import CATEGORIES, sample_scene  # noqa: E402
from pgvlr.vlm import MockVLM  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
RECORD_EVERY = 40            # physics steps per frame (0.08 s)
FPS = 25                     # playback ~2x real time


def _font(size):
    for p in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def annotate(frames, events, dt, agent, outcome):
    """Burn the agent's latest reasoning step into each frame."""
    f_big, f_small = _font(17), _font(14)
    msgs = [(t, k, m) for t, k, m in events if k in ("AGENT", "REFLEX", "DAMAGE") and not m.startswith(("instruction", "VLM:"))]
    out = []
    for i, fr in enumerate(frames):
        t = i * dt
        cur = [m for (tt, k, m) in msgs if tt <= t]
        im = Image.fromarray(fr)
        d = ImageDraw.Draw(im, "RGBA")
        W, H = im.size
        d.rectangle([0, 0, W, 30], fill=(20, 24, 30, 200))
        d.text((10, 6), f"{agent}   t = {t:5.1f} s", font=f_big, fill=(255, 255, 255))
        if cur:
            lines = textwrap.wrap(cur[-1], 70)[:3]
            h = 10 + 19 * len(lines)
            d.rectangle([0, H - h, W, H], fill=(20, 24, 30, 200))
            for j, ln in enumerate(lines):
                d.text((10, H - h + 5 + 19 * j), ln, font=f_small, fill=(255, 235, 160))
        if i >= len(frames) - 12:
            col = (40, 160, 80, 230) if outcome.startswith("SUCCESS") else (200, 50, 50, 230)
            d.rectangle([W - 330, 36, W - 10, 72], fill=col)
            d.text((W - 320, 44), outcome, font=f_big, fill=(255, 255, 255))
        out.append(np.asarray(im))
    return out


def plot_traces(env, res, path):
    L = env.log
    t = np.array([r["t"] for r in L])
    fig, axes = plt.subplots(4, 1, figsize=(8.5, 7.2), sharex=True)
    ink, sub = "#191919", "#666666"
    series = [
        ("grip_cmd", "Commanded grip (N)", "#257de0"),
        ("touch_l", "Tactile normal force,\nleft pad (N)", "#257de0"),
        ("load", "Wrist load (N)", "#257de0"),
        ("slip", "Tactile slip (mm)", "#257de0"),
    ]
    for ax, (k, lab, c) in zip(axes, series):
        y = np.array([r[k] for r in L]) * (1000 if k == "slip" else 1)
        ax.plot(t, y, color=c, lw=1.6)
        ax.set_ylabel(lab, color=ink, fontsize=9)
        ax.grid(axis="y", color="#e6e6e6", lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=sub, labelsize=8)
    axes[2].axhline(res.mass * 9.81, color=sub, lw=1, ls="--")
    axes[2].text(t[-1], res.mass * 9.81, f" true weight {res.mass * 9.81:.1f} N", va="bottom", ha="right",
                 fontsize=8, color=sub)
    axes[3].set_ylim(-1, 8)
    axes[3].axhline(2, color=sub, lw=1, ls=":")
    axes[3].text(t[0], 2.2, " slip alarm (2 mm)", fontsize=8, color=sub)
    groups = {}
    for tt, k, m in env.events:
        if k in ("AGENT", "REFLEX", "DAMAGE") and not m.startswith(("instruction", "VLM:")):
            short = "slip reflex" if k == "REFLEX" else m.split(":")[0].split("->")[0].split("(")[0].strip()[:18]
            key = round(tt, 1)
            if short.lower() not in [x.lower() for x in groups.get(key, [])]:
                groups.setdefault(key, []).append(short)
    top = axes[0].get_ylim()[1]
    for tt, labels in groups.items():
        for ax in axes:
            ax.axvline(tt, color="#bbbbbb", lw=0.8, zorder=0)
        axes[0].text(tt - 0.08, top, " + ".join(labels), rotation=90, fontsize=7, color=sub, va="top", ha="right")
    axes[-1].set_xlabel("Simulated time (s)", color=ink, fontsize=9)
    fig.suptitle(f"Sensor traces, {res.agent} agent: {CATEGORIES[res.category]['label']} holding "
                 f"{res.liquid} (fill {res.fill:.2f}, {res.mass:.2f} kg)", fontsize=10.5, color=ink, x=0.02, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="sample_bottle", choices=list(CATEGORIES))
    ap.add_argument("--seed", type=int, default=1323)
    ap.add_argument("--agents", nargs="+", default=["open_loop", "grounded"])
    ap.add_argument("--tag", default="main")
    ap.add_argument("--camera", default="front")
    args = ap.parse_args()
    out = os.path.join(RESULTS, f"demo_{args.tag}")
    os.makedirs(out, exist_ok=True)
    for name in args.agents:
        rng = np.random.default_rng(args.seed)
        scene, _ = sample_scene(rng, args.category)
        env = GloveboxEnv(scene, np.random.default_rng(args.seed + 1), record_every=RECORD_EVERY,
                          render_size=(480, 640), camera=args.camera)
        res = AGENTS[name](env, MockVLM(np.random.default_rng(args.seed + 2)), np.random.default_rng(args.seed + 3)).run()
        if res.success:
            outcome = "SUCCESS: correct bin"
        elif res.damaged:
            outcome = "FAIL: container breached"
        elif res.escalated:
            outcome = "SAFE STOP: escalated"
        elif res.final_bin is None:
            outcome = "FAIL: container dropped"
        else:
            outcome = f"FAIL: wrong bin ({res.final_bin})"
        dt = RECORD_EVERY * env.model.opt.timestep
        frames = annotate(env.frames, env.events, dt, name, outcome)
        imageio.mimsave(os.path.join(out, f"{name}.gif"), frames[::2], duration=2 / FPS, loop=0)
        for frac in (0.15, 0.35, 0.55, 0.75, 1.0):
            i = min(int(frac * len(frames)), len(frames) - 1)
            Image.fromarray(frames[i]).save(os.path.join(out, f"{name}_frame{int(frac * 100):03d}.png"))
        plot_traces(env, res, os.path.join(out, f"{name}_traces.png"))
        with open(os.path.join(out, f"{name}_log.txt"), "w") as f:
            f.write("\n".join(res.log) + f"\n\nOUTCOME: {outcome}\n")
        print(f"{name:10s} {outcome}")
        print("\n".join("   " + l for l in res.log))
        env.close()


if __name__ == "__main__":
    main()
