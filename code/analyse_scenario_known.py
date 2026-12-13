"""Summarise all ten VCBM seeds (known substances only) in the physics simulation, for the slides.

    python analyse_scenario_known.py   # -> ../results/scenario_known/summary.json
"""
from __future__ import annotations

import csv
import glob
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.vlm import RESULTS  # noqa: E402

OUT = os.path.join(RESULTS, "scenario_known")


def outcome(rows):
    c = Counter(r["outcome"] for r in rows)
    fr = [r for r in rows if float(r["debris"]) >= 0.2 and r["target_ok"] == "True"]
    return dict(sorted=c["success"], unsafe=c["hazard"] + c["breached"] + c["lost"], wrong_container=c["wrong_target"],
                dry_in_liquid_bin=c["misroute"], handover=c["handover"],
                fragments_handed_over=sum(r["outcome"] == "handover" for r in fr), fragments=len(fr),
                time=round(sum(float(r["sim_time"]) for r in rows) / len(rows), 1))


def main():
    s = {}
    files = glob.glob(os.path.join(OUT, "sim", "vcbm_seed*_ep*.csv")) + \
        glob.glob(os.path.join(RESULTS, "learning_long", "sim", "vcbm_seed*_ep5000000.csv"))   # seeds 0-4
    for f in sorted(files):
        seed, ep = map(int, re.findall(r"seed(\d+)_ep(\d+)", f)[0])
        s.setdefault(str(ep), {})[str(seed)] = outcome(list(csv.DictReader(open(f))))
    full = [r for r in csv.DictReader(open(os.path.join(RESULTS, "vcbm_episodes.csv"))) if r["agent"] == "full"]
    task = {}
    for d in ("learning_long", "scenario_known"):
        for r in csv.DictReader(open(os.path.join(RESULTS, d, "checkpoints.csv"))):
            task.setdefault(r["method"], {}).setdefault(int(r["seed"]), []).append((int(r["episode"]), float(r["test_score"])))
    last = {m: [max(v)[1] for v in by.values()] for m, by in task.items()}      # score at each seed's last checkpoint
    rule_task = json.load(open(os.path.join(RESULTS, "learning_long", "run_meta.json")))["rule_test"]
    res = dict(rule=outcome(full), vcbm=s, task_score=dict(rule=rule_task, vcbm=[min(last["vcbm"]), max(last["vcbm"])],
                                                             uniform=[min(last["uniform"]), max(last["uniform"])]))
    json.dump(res, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
