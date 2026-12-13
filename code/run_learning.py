"""Learn the sorting decision from a delayed score: VCBM against uniform credit.

    python run_learning.py                 # -> ../results/learning/{curves.csv, test.csv, summary.json}

Training containers get VLM answers resampled from the real answers on the
development scenes (same container type, same liquid/dry truth). Validation
uses fresh containers made the same way. The test uses the 400 unseen
scenes and the VLM's real answers on them, as in run_experiments.py.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.learning import (ACTIONS, COMPONENTS, HAND, TRUE_ROLES, UniformCredit, VCBM, make_case,  # noqa: E402
                            rule_act, run_episode)
from pgvlr.scene import CATEGORIES, sample_scene  # noqa: E402
from pgvlr.vlm import RESULTS, load_claims, reliability  # noqa: E402
from run_experiments import TEST_SEED, seeds  # noqa: E402

TRAIN_SEED, VAL_SEED = 3_000_000, 3_500_000
OUT = os.path.join(RESULTS, "learning")
_CL = _REL = _POOL = None


def setup():
    global _CL, _REL, _POOL
    if _CL is None:
        _CL = load_claims()
        dev = [v for k, v in _CL.items() if k.startswith("dev_")]
        _REL = reliability(dev)
        _POOL = defaultdict(list)                      # (type, liquid) -> real dev answers about the right container
        for d in dev:
            if d["target"] and d["tags"][d["target"] - 1] == "obj0":
                _POOL[(d["truth"], d["liquid"])].append((d["material"], d["contents"]))
    return _CL, _REL, _POOL


def build(job):
    split, category, seed = job
    cl, rel, pool = setup()
    scene = sample_scene(np.random.default_rng(seed), category)
    if split == "test":
        e = cl[f"test_{seed}"]
        name = e["tags"][e["target"] - 1] if e["target"] else "obj0"
        obj = next(o for o in scene.objects if o.name == name)
        material, contents = e["material"], e["contents"]
    else:
        obj = scene.objects[0]
        opts = pool[(obj.category, obj.has_liquid)]
        material, contents = opts[np.random.default_rng(seed + 7).integers(len(opts))]
    return make_case(obj, material, contents, rel, seed + 3)


def evaluate(policy, cases, base=0):
    """Greedy run on fixed cases; counter noise is seeded per case so every method sees the same."""
    out, total = Counter(), 0.0
    for i, c in enumerate(cases):
        task, _, g = run_episode(c, policy, np.random.default_rng(base + i))
        out[task.outcome() + ("+frag" if c.fragment and task.outcome() != "handover" else "")] += 1
        out["_probed"] += task.probed
        out["_weighed"] += task.weighed
        out["_tests"] += task.spent
        out["_refused_drum"] += task.shielded
        total += g
    return total / len(cases), out


def greedy(learner):
    return lambda task, s: learner.act(s, explore=False) if task.deciding() else HAND


def snapshot(learner):
    return dict(roles=list(learner.roles), contexts=[list(c) for c in learner.contexts],
                q=[[list(k), [[w.n, w.mean, w.m2] for w in row]] for k, row in learner.q.items()])


def train(job):
    method, seed, episodes, every, checkpoints, out_dir = job
    train_cases, val_cases = DATA["train"], DATA["val"]
    state = os.path.join(out_dir, "state", f"{method}_seed{seed}.pkl") if out_dir else None
    if state and os.path.exists(state):                # continue where the last run stopped
        with open(state, "rb") as f:
            start, rng, learner, curve, marks = pickle.load(f)
    else:
        start, rng = 0, np.random.default_rng(10_000 + seed)
        learner = (VCBM if method == "vcbm" else UniformCredit)(np.random.default_rng(20_000 + seed))
        curve, marks = [], []
    for ep in range(start + 1, episodes + 1):
        c = train_cases[rng.integers(len(train_cases))]
        run_episode(c, lambda task, s: learner.act(s), rng, learner)
        if ep % every == 0:
            curve.append((ep, evaluate(greedy(learner), val_cases)[0]))
        if ep in checkpoints:
            val = evaluate(greedy(learner), val_cases)[0]
            score, out = evaluate(greedy(learner), DATA["test"], base=900_000)
            marks.append(dict(episode=ep, val_score=val, test_score=score, test_out=dict(out), keys=len(learner.q)))
            if method == "vcbm" and out_dir:
                os.makedirs(os.path.join(out_dir, "policies"), exist_ok=True)
                json.dump(snapshot(learner), open(os.path.join(out_dir, "policies", f"vcbm_seed{seed}_ep{ep}.json"), "w"))
    if state:
        os.makedirs(os.path.dirname(state), exist_ok=True)
        with open(state, "wb") as f:
            pickle.dump((max(start, episodes), rng, learner, curve, marks), f)
    score, out = evaluate(greedy(learner), DATA["test"], base=900_000)
    roles = getattr(learner, "roles", None)
    return dict(method=method, seed=seed, curve=curve, test_score=score, test_out=dict(out),
                roles=list(roles) if roles else None, keys=len(learner.q), marks=marks,
                policy=snapshot(learner) if method == "vcbm" else None)


DATA = {}


def share(data):
    DATA.update(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=1000, help="training containers per type")
    ap.add_argument("--val", type=int, default=100, help="validation containers per type")
    ap.add_argument("--episodes", type=int, default=20_000)
    ap.add_argument("--every", type=int, default=250)
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--seed-start", type=int, default=0, help="first seed number")
    ap.add_argument("--checkpoints", type=int, nargs="*", default=[], help="episodes at which to save and test")
    ap.add_argument("--methods", nargs="+", default=["vcbm", "uniform"])
    ap.add_argument("--out", default="learning", help="output folder in ../results")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    global OUT
    OUT = os.path.join(RESULTS, a.out)
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    jobs = {"train": [("train", c, s) for c, s in seeds(TRAIN_SEED, a.train)],
            "val": [("val", c, s) for c, s in seeds(VAL_SEED, a.val)],
            "test": [("test", c, s) for c, s in seeds(TEST_SEED, 100)]}
    with Pool(a.workers) as pool:
        for k, j in jobs.items():
            DATA[k] = pool.map(build, j, chunksize=16)
    print(f"cases built in {time.time() - t0:.0f}s:", {k: len(v) for k, v in DATA.items()})

    rule = lambda task, s: rule_act(task) if task.deciding() else HAND  # noqa: E731
    rule_val = evaluate(rule, DATA["val"])[0]
    rule_test, rule_out = evaluate(rule, DATA["test"], base=900_000)
    print(f"rule: validation {rule_val:.3f}, test {rule_test:.3f} {dict(rule_out)}")

    t0 = time.time()
    jobs = [(m, s, a.episodes, a.every, set(a.checkpoints), OUT) for s in range(a.seed_start, a.seed_start + a.seeds) for m in a.methods]
    with Pool(a.workers, initializer=share, initargs=(DATA,)) as pool:
        runs = pool.map(train, jobs, chunksize=1)
    print(f"{len(runs)} training runs in {time.time() - t0:.0f}s")

    kept = {}                                   # rows of learners not rerun this time are kept as they were
    for name in ("curves.csv", "checkpoints.csv", "test.csv"):
        path = os.path.join(OUT, name)
        kept[name] = [r for r in csv.reader(open(path))][1:] if os.path.exists(path) else []
        kept[name] = [r for r in kept[name] if r[0] not in a.methods]
    with open(os.path.join(OUT, "curves.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "seed", "episode", "val_score"])
        w.writerows(kept["curves.csv"])
        for r in runs:
            for ep, v in r["curve"]:
                w.writerow([r["method"], r["seed"], ep, f"{v:.4f}"])
    with open(os.path.join(OUT, "checkpoints.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "seed", "episode", "val_score", "test_score", "outcomes", "keys"])
        w.writerows(kept["checkpoints.csv"])
        for r in runs:
            for k in r["marks"]:
                w.writerow([r["method"], r["seed"], k["episode"], f"{k['val_score']:.4f}", f"{k['test_score']:.4f}",
                            json.dumps(k["test_out"]), k["keys"]])
    with open(os.path.join(OUT, "test.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "seed", "test_score", "outcomes", "keys", "roles"])
        w.writerows(kept["test.csv"])
        for r in runs:
            w.writerow([r["method"], r["seed"], f"{r['test_score']:.4f}", json.dumps(r["test_out"]), r["keys"],
                        json.dumps(r["roles"])])
    json.dump(dict(rule_val=rule_val, rule_test=rule_test, rule_test_out=dict(rule_out), args=vars(a),
                   actions=ACTIONS, components=COMPONENTS, true_roles=TRUE_ROLES),
              open(os.path.join(OUT, "run_meta.json"), "w"), indent=1)
    # the robot in the physics simulation uses the seed with the best final validation score (never the test score)
    pick = max((r for r in runs if r["method"] == "vcbm"), key=lambda r: r["curve"][-1][1])
    json.dump(dict(pick["policy"], seed=pick["seed"], val_score=pick["curve"][-1][1]),
              open(os.path.join(OUT, "vcbm_policy.json"), "w"))
    print(f"saved VCBM policy from seed {pick['seed']} (validation {pick['curve'][-1][1]:.3f})")
    for m in a.methods:
        rs = [r for r in runs if r["method"] == m]
        print(m, f"test {np.mean([r['test_score'] for r in rs]):.3f}",
              f"final val {np.mean([r['curve'][-1][1] for r in rs]):.3f}",
              f"keys {np.mean([r['keys'] for r in rs]):.0f}")


if __name__ == "__main__":
    main()
