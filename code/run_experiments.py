"""Compare the agents on identical scenes.

    python run_experiments.py --episodes 100            # main experiment -> ../results/episodes.csv
    python run_experiments.py --sweep --episodes 25     # fingertip imperfection sweep -> ../results/sweep.csv
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from dataclasses import asdict
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.agents import AGENTS, DEFAULT_AGENTS  # noqa: E402
from pgvlr.env import GloveboxEnv  # noqa: E402
from pgvlr.scene import CATEGORIES, sample_scene  # noqa: E402
from pgvlr.vlm import RESULTS, claim_for, load_claims, reliability  # noqa: E402

DEV_SEED, TEST_SEED = 900_000, 2_000_000      # development scenes are never used for results
_CL = _REL = None


def seeds(base, n):
    return [(c, base + 10_000 * k + 10 * i) for k, c in enumerate(CATEGORIES) for i in range(n)]


def claims():
    global _CL, _REL
    if _CL is None:
        _CL = load_claims()
        _REL = reliability([v for k, v in _CL.items() if k.startswith("dev_")])
    return _CL, _REL


def make(agent, category, seed, nuisance=1.0, split="test", **env_kw):
    cl, rel = claims()
    e = cl[f"{split}_{seed}"]
    env = GloveboxEnv(sample_scene(np.random.default_rng(seed), category), np.random.default_rng(seed + 1), **env_kw)
    return env, AGENTS[agent](env, claim_for(e, e["tags"]), rel, seed + 2, nuisance)


def run_one(job):
    agent, category, seed, nuisance, split = job
    env, ag = make(agent, category, seed, nuisance, split)
    d = asdict(ag.run())
    env.close()
    d.pop("log")
    return dict(d, seed=seed, nuisance=nuisance)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=100, help="scenes per container type")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--dev", action="store_true", help="debug on development scenes")
    ap.add_argument("--agents", nargs="+", default=DEFAULT_AGENTS, help="robots to run (default: all but the slosh study)")
    ap.add_argument("--out", help="output name in ../results, without .csv")
    a = ap.parse_args()
    split, base = ("dev", DEV_SEED) if a.dev else ("test", TEST_SEED)
    if a.sweep:
        jobs = [("full", c, s, k, split) for k in (0.0, 1.0, 2.0, 3.0, 4.0) for c, s in seeds(base, a.episodes)]
    else:
        jobs = [(ag, c, s, 1.0, split) for c, s in seeds(base, a.episodes) for ag in a.agents]
    t0 = time.time()
    with Pool(a.workers) as pool:
        rows = pool.map(run_one, jobs, chunksize=4)
    print(f"{len(rows)} episodes in {time.time() - t0:.0f}s")
    name = a.out or ("dev" if a.dev else "sweep" if a.sweep else "episodes")
    with open(os.path.join(RESULTS, name + ".csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    for key in sorted({(r["agent"], r["nuisance"]) for r in rows}, key=lambda k: (list(AGENTS).index(k[0]), k[1])):
        rs = [r for r in rows if (r["agent"], r["nuisance"]) == key]
        print(f"{key[0]:16s} x{key[1]:.0f}", dict(Counter(r["outcome"] for r in rs)), f"t={np.mean([r['sim_time'] for r in rs]):.0f}s",
              dict(Counter(r["reason"] for r in rs if r["reason"])))


if __name__ == "__main__":
    main()
