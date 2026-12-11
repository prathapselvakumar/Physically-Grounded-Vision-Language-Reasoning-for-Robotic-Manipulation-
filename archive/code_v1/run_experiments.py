"""Monte-Carlo comparison of the four agents.

Every agent sees exactly the same scenes, perception noise and VLM guesses
(common random numbers), so differences come from the agents alone.

    python run_experiments.py --episodes 60 --workers 8
Outputs go to ../results/: episodes.csv, summary.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from dataclasses import asdict
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.agents import AGENTS  # noqa: E402
from pgvlr.env import GloveboxEnv  # noqa: E402
from pgvlr.scene import CATEGORIES, sample_scene  # noqa: E402
from pgvlr.vlm import MockVLM  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")


def run_one(job):
    agent, category, seed = job
    rng = np.random.default_rng(seed)
    scene, _ = sample_scene(rng, category)
    env = GloveboxEnv(scene, np.random.default_rng(seed + 1))
    res = AGENTS[agent](env, MockVLM(np.random.default_rng(seed + 2)), np.random.default_rng(seed + 3)).run()
    env.close()
    d = asdict(res)
    d["seed"] = seed
    d.pop("log")
    return d


def summarise(rows):
    out = {}
    for a in AGENTS:
        rs = [r for r in rows if r["agent"] == a]
        n = len(rs)
        out[a] = dict(
            n=n,
            success=sum(r["success"] for r in rs) / n,
            wrong_bin=sum((r["final_bin"] is not None) and (r["final_bin"] != r["correct_bin"]) and not r["damaged"] for r in rs) / n,
            dropped_lost=sum((r["final_bin"] is None) and not r["escalated"] and not r["damaged"] for r in rs) / n,
            damaged=sum(r["damaged"] for r in rs) / n,
            escalated=sum(r["escalated"] and not r["damaged"] for r in rs) / n,
            drop_events=sum(r["drops"] for r in rs) / n,
            mean_time=float(np.mean([r["sim_time"] for r in rs])),
            by_category={c: sum(r["success"] for r in rs if r["category"] == c) / max(1, sum(r["category"] == c for r in rs))
                         for c in CATEGORIES},
        )
    g = [r for r in rows if r["agent"] == "grounded" and r["category"] in ("sample_bottle", "glass_jar")]
    liq = [r for r in g if r["liquid_est"] is not None]
    wet = [r for r in liq if r["liquid"] != "empty" and r["fill_est"] is not None]
    out["electro_tactile"] = dict(
        n=len(liq),
        liquid_id_accuracy=sum(r["liquid_est"] == r["liquid"] for r in liq) / max(1, len(liq)),
        fill_mae=float(np.mean([abs(r["fill_est"] - r["fill"]) for r in wet])) if wet else None,
        mass_pred_mae=float(np.mean([abs(r["mass_pred"] - r["mass"]) for r in g if r["mass_pred"] is not None])),
        anomalies_flagged=sum(r["anomaly"] for r in g),
        debris_cases=sum(r["debris"] for r in g),
        debris_flagged=sum(r["anomaly"] and r["debris"] for r in g),
    )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=60, help="episodes per category per agent")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--seed", type=int, default=1000)
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    jobs = [(a, c, args.seed + 17 * i + 1000 * k) for k, c in enumerate(CATEGORIES)
            for i in range(args.episodes) for a in AGENTS]
    t0 = time.time()
    with Pool(args.workers) as pool:
        rows = pool.map(run_one, jobs, chunksize=4)
    print(f"{len(rows)} episodes in {time.time() - t0:.0f}s")
    with open(os.path.join(RESULTS, "episodes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = summarise(rows)
    with open(os.path.join(RESULTS, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    for a in AGENTS:
        s = summary[a]
        print(f"{a:10s} success {s['success']:.2f}  wrong-bin {s['wrong_bin']:.2f}  lost {s['dropped_lost']:.2f}  "
              f"damaged {s['damaged']:.2f}  escalated {s['escalated']:.2f}  drops/ep {s['drop_events']:.2f}  "
              f"t {s['mean_time']:.1f}s  " + " ".join(f"{c[:6]}={v:.2f}" for c, v in s["by_category"].items()))
    print(json.dumps(summary["electro_tactile"], indent=2))


if __name__ == "__main__":
    main()
