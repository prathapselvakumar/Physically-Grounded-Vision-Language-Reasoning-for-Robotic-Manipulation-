"""Numbers for the shake test and for VCBM learning the senses (README Section 4.5).

    python analyse_slosh.py        # reads results/{slosh,raw,raw8}.csv and the learning folders
    -> ../results/slosh_summary.json

The physics robots ran on the same 400 test scenes as episodes.csv; paired comparisons use exact McNemar tests.
"""
from __future__ import annotations

import csv
import json
import os
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "..", "results")
FILES = {"slosh.csv": ("full", "full_slosh", "vcbm_slosh"), "raw.csv": ("vcbm_raw",), "raw8.csv": ("vcbm_raw8",)}
UNSAFE = ("hazard", "lost", "breached")
CATS = ("sample_bottle", "glass_jar", "sealed_canister", "shielded_pot")
# learning task: folder, episodes of the final snapshot
LEARN = {"vcbm_slosh": ("learning_slosh", 3_000_000), "vcbm_raw": ("learning_raw", 3_000_000),
         "vcbm_raw8": ("learning_raw8", 4_000_000)}


def mcnemar(x, y):
    n, k = x + y, min(x, y)
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def main():
    by = {}
    for f, names in FILES.items():
        for r in csv.DictReader(open(os.path.join(RESULTS, f))):
            if r["agent"] in names:
                by.setdefault(r["agent"], {})[r["seed"]] = r
    out = {"physics": {}, "paired": {}, "learning": {}}
    for a, rows in by.items():
        rs = list(rows.values())
        cnt = lambda f: sum(1 for r in rs if f(r))  # noqa: E731
        out["physics"][a] = dict(
            n=len(rs), sorted=cnt(lambda r: r["outcome"] == "success"), handover=cnt(lambda r: r["outcome"] == "handover"),
            unsafe=cnt(lambda r: r["outcome"] in UNSAFE), liquid_in_drum=cnt(lambda r: r["outcome"] == "hazard"),
            dry_in_liquid_bin=cnt(lambda r: r["outcome"] == "misroute"),
            wrong_container=cnt(lambda r: r["outcome"] == "wrong_target"),
            time=round(sum(float(r["sim_time"]) for r in rs) / len(rs), 1),
            sorted_by_type={c: cnt(lambda r: r["category"] == c and r["outcome"] == "success") for c in CATS})
    ok = lambda r: r["outcome"] == "success"  # noqa: E731
    bad = lambda r: r["outcome"] in UNSAFE  # noqa: E731
    for a, b in (("full", "full_slosh"), ("full_slosh", "vcbm_slosh"), ("vcbm_slosh", "vcbm_raw"),
                 ("vcbm_slosh", "vcbm_raw8"), ("vcbm_raw", "vcbm_raw8"), ("full", "vcbm_raw8")):
        if a not in by or b not in by:
            continue
        res = {}
        for name, f in (("sorted", ok), ("unsafe", bad)):
            x = sum(f(by[a][s]) and not f(by[b][s]) for s in by[a])     # only the first robot
            y = sum(f(by[b][s]) and not f(by[a][s]) for s in by[a])     # only the second
            res[name] = dict(only_first=x, only_second=y, p=mcnemar(x, y))
        out["paired"][f"{a}->{b}"] = res
    for a, (folder, ep) in LEARN.items():
        path = os.path.join(RESULTS, folder, "checkpoints.csv")
        if not os.path.exists(path):
            continue
        rows = [r for r in csv.DictReader(open(path)) if r["method"] == "vcbm"]
        snaps = sorted({int(r["episode"]) for r in rows})
        out["learning"][a] = dict(
            episodes=ep, rule=json.load(open(os.path.join(RESULTS, folder, "run_meta.json")))["rule_test"],
            by_episode={e: sorted(float(r["test_score"]) for r in rows if int(r["episode"]) == e) for e in snaps})
    json.dump(out, open(os.path.join(RESULTS, "slosh_summary.json"), "w"), indent=1)
    for a, v in out["physics"].items():
        print(a, {k: v[k] for k in ("sorted", "handover", "unsafe", "liquid_in_drum", "time")}, v["sorted_by_type"])
    for k, v in out["paired"].items():
        print(k, v)
    for a, v in out["learning"].items():
        print(a, "rule", round(v["rule"], 3), {e: [round(x, 3) for x in s] for e, s in v["by_episode"].items()})


if __name__ == "__main__":
    main()
