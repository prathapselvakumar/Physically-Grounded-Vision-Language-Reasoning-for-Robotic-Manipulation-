"""Keep training VCBM seeds in steps until they converge.

    python run_until_converged.py --out learning_long --seed-start 0     # seeds 0-4
    python run_until_converged.py --out scenario_known --seed-start 5    # seeds 5-9
    -> ../results/<out>/convergence.csv

After each step, every seed's policy is compared with the one before. Two tests are logged:

* strict: no greedy action changed and no value tried at least N_SETTLED times moved by more than TOL.
  Near-ties make this fail for ever: two actions worth the same swap places with each new sample.
* practical (used to stop): no clear change of decision, that is no new greedy action that beats the old one by
  more than Z_CLEAR standard errors, and the score on the test containers moved by less than SCORE_TOL.

Training stops when every seed passes the practical test, or at --max episodes.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import pickle
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.learning import best, load_policy  # noqa: E402
from pgvlr.vlm import RESULTS  # noqa: E402

TOL, N_SETTLED, Z_CLEAR, SCORE_TOL = 0.01, 100, 2.0, 0.005


def compare(old, new):
    a, b = load_policy(old).q, load_policy(new).q
    dv, flips, clear, n = 0.0, 0, 0, 0
    for k, row in b.items():
        if k not in a:
            continue
        n += 1
        g0, g1 = best(a[k]), best(row)
        if g0 != g1:
            flips += 1
            se = math.sqrt(row[g0].se() ** 2 + row[g1].se() ** 2) if row[g0].n > 1 and row[g1].n > 1 else math.inf
            clear += (row[g1].mean - row[g0].mean) > Z_CLEAR * se
        for w0, w1 in zip(a[k], row):
            if w0.n >= N_SETTLED and w1.n >= N_SETTLED:
                dv = max(dv, abs(w1.mean - w0.mean))
    return dv, flips, clear, n


def test_scores(out):
    s = {}
    for r in csv.DictReader(open(os.path.join(out, "checkpoints.csv"))):
        if r["method"] == "vcbm":
            s[(int(r["seed"]), int(r["episode"]))] = float(r["test_score"])
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="learning_long")
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--step", type=int, default=250_000)
    ap.add_argument("--max", type=int, default=5_000_000)
    a = ap.parse_args()
    out = os.path.join(RESULTS, a.out)
    seeds = list(range(a.seed_start, a.seed_start + a.seeds))

    def done_so_far(s):
        with open(os.path.join(out, "state", f"vcbm_seed{s}.pkl"), "rb") as f:
            return pickle.load(f)[0]

    log = os.path.join(out, "convergence.csv")
    new_file = not os.path.exists(log)
    with open(log, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["seed", "from", "to", "max_value_change", "greedy_changes", "clear_changes", "keys_compared",
                        "test_score", "test_score_change", "strict_converged", "practical_converged"])
        ep = min(done_so_far(s) for s in seeds)
        while ep < a.max:
            nxt = ep + a.step
            subprocess.run([sys.executable, "run_learning.py", "--seeds", str(a.seeds), "--seed-start",
                            str(a.seed_start), "--episodes", str(nxt), "--every", "10000", "--checkpoints", str(nxt),
                            "--out", a.out, "--methods", "vcbm"], check=True,
                           cwd=os.path.dirname(os.path.abspath(__file__)), stdout=subprocess.DEVNULL)
            sc, ok_all = test_scores(out), []
            for s in seeds:
                p = lambda e: os.path.join(out, "policies", f"vcbm_seed{s}_ep{e}.json")  # noqa: E731
                dv, flips, clear, n = compare(p(ep), p(nxt))
                ds = abs(sc[(s, nxt)] - sc[(s, ep)]) if (s, ep) in sc else math.inf
                strict = flips == 0 and dv <= TOL
                practical = clear == 0 and ds < SCORE_TOL
                ok_all.append(practical)
                w.writerow([s, ep, nxt, f"{dv:.4f}", flips, clear, n, f"{sc[(s, nxt)]:.4f}", f"{ds:.4f}", strict,
                            practical])
                print(f"seed {s} {ep:>9,} -> {nxt:>9,}: decisions changed {flips} (clear {clear}), largest value "
                      f"change {dv:.3f}, test score {sc[(s, nxt)]:.4f} ({ds:+.4f}){'  converged' if practical else ''}",
                      flush=True)
            f.flush()
            ep = nxt
            if all(ok_all):
                print(f"all seeds converged at {ep:,} episodes", flush=True)
                break
        else:
            print(f"stopped at the cap of {a.max:,} episodes", flush=True)


if __name__ == "__main__":
    main()
