"""Every number reported in the README, proposal and slides -> ../results/summary.json (and printed)."""
import csv
import json
import math
import os
import sys
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgvlr.scene import CATEGORIES, CONTENTS  # noqa: E402
from pgvlr.vlm import MATERIAL_TO_CAT, RESULTS, load_claims  # noqa: E402

OUT = ["success", "handover", "hazard", "misroute", "lost", "breached", "not_lifted", "wrong_target"]
UNSAFE = {"hazard", "lost", "breached"}
SEE = ("sample_bottle", "glass_jar")


def wilson(k, n, z=1.96):
    if n == 0:
        return dict(k=0, n=0, p=None, lo=None, hi=None)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return dict(k=int(k), n=int(n), p=round(p, 4), lo=round(max(c - h, 0), 4), hi=round(min(c + h, 1), 4))


def paired(a, b, f):
    keys = list(a)
    d = np.array([f(b[k]) - f(a[k]) for k in keys], float)
    up, down = int((d > 0).sum()), int((d < 0).sum())
    n = up + down
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n) if n else 1.0
    se = d.std(ddof=1) / math.sqrt(len(d))
    return dict(diff=round(d.mean(), 4), lo=round(d.mean() - 1.96 * se, 4), hi=round(d.mean() + 1.96 * se, 4), up=up, down=down,
                p=float(f"{p:.2g}"))


def load(name):
    with open(os.path.join(RESULTS, name)) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("fill", "mass", "debris", "p_liquid", "fill_est", "mass_est", "mass_pred", "mass_p", "sim_time", "slips", "stations", "nuisance"):
            r[k] = float(r[k]) if r[k] not in ("", "None") else None
        for k in ("vlm_refuted", "type_mismatch", "handled_liquid", "target_ok", "reprobed", "collateral", "degraded", "wet_outside"):
            r[k] = r[k] == "True"
        r["liquid"] = CONTENTS[r["contents"]]["liquid"]
        r["key"] = (r["category"], r["seed"])
    return rows


def block(rs):
    n, c = len(rs), Counter(r["outcome"] for r in rs)
    acted = [r for r in rs if r["outcome"] != "handover"]                  # everything not given to the operator
    return dict(n=n, **{o: wilson(c[o], n) for o in OUT}, unsafe=wilson(sum(c[o] for o in UNSAFE), n),
                acted_success=wilson(c["success"], len(acted)), acted_unsafe=wilson(sum(c[o] for o in UNSAFE), len(acted)),
                acted_not_right=wilson(len(acted) - c["success"], len(acted)),
                mean_time=round(float(np.mean([r["sim_time"] for r in rs])), 1),
                reasons=dict(Counter(r["reason"] for r in rs if r["reason"])))


def main():
    rows = load("episodes.csv")
    agents = list(dict.fromkeys(r["agent"] for r in rows))
    by = {a: {r["key"]: r for r in rows if r["agent"] == a} for a in agents}
    S = dict(scenes=len(by[agents[0]]), liquid_scenes=sum(r["liquid"] for r in by[agents[0]].values()))
    S["agents"] = {a: block(list(by[a].values())) for a in agents}
    S["by_category"] = {a: {c: block([r for r in by[a].values() if r["category"] == c]) for c in CATEGORIES} for a in agents}
    ok, unsafe = (lambda r: r["outcome"] == "success"), (lambda r: r["outcome"] in UNSAFE)
    S["paired"] = {f"{a}->{b}": dict(success=paired(by[a], by[b], ok), unsafe=paired(by[a], by[b], unsafe)) for a, b in (
        ("open_loop", "touch"), ("touch", "touch_vlm"), ("touch", "fingertip"), ("touch_vlm", "full"), ("fingertip", "full"),
        ("check_strict", "full"), ("check_act", "check_strict"), ("believe", "full"), ("target_only", "full"), ("believe_act", "check_act"), ("check_act", "full"), ("open_loop", "retry"), ("open_loop", "full"))}
    # if every touch agent had to choose a bin, using its own belief
    S["forced_choice"] = {a: {g: wilson(sum((r["p_liquid"] > 0.5) == r["handled_liquid"] for r in q), len(q)) for g, q in (
        ("all", [r for r in by[a].values() if r["p_liquid"] is not None]),
        ("plastic_glass", [r for r in by[a].values() if r["p_liquid"] is not None and r["handled_category"] in SEE]))}
        for a in ("touch", "touch_vlm", "fingertip", "target_only", "believe", "full")}
    # the hand-over trade-off: what other commit thresholds would have given (belief only)
    S["threshold_sweep"] = {ag: [] for ag in ("touch_vlm", "full")}
    for ag, out in S["threshold_sweep"].items():
        q = [r for r in by[ag].values() if r["p_liquid"] is not None]
        for lo, hi in ((0.01, 0.95), (0.02, 0.9), (0.05, 0.8), (0.1, 0.7), (0.2, 0.6), (0.5, 0.5)):
            com = [r for r in q if r["p_liquid"] <= lo or r["p_liquid"] >= hi]
            out.append(dict(lo=lo, hi=hi, committed=len(com), n=len(q), hazard=sum(r["handled_liquid"] and r["p_liquid"] <= lo for r in com),
                            misroute=sum((not r["handled_liquid"]) and r["p_liquid"] >= hi for r in com)))
    # fingertip on plastic and glass
    g = [r for r in by["fingertip"].values() if r["category"] in SEE and r["contents_est"]]
    wet = [r for r in g if r["liquid"]]
    S["fingertip"] = dict(
        n=len(g), liquid_vs_dry=wilson(sum(CONTENTS[r["contents_est"]]["liquid"] == r["liquid"] for r in g), len(g)),
        by_contents={c: dict(n=sum(r["contents"] == c for r in g), read_as=dict(Counter(r["contents_est"] for r in g if r["contents"] == c)))
                     for c in CONTENTS},
        residue_under_15pct=wilson(sum(CONTENTS[r["contents_est"]]["liquid"] for r in wet if r["fill"] < 0.15), sum(r["fill"] < 0.15 for r in wet)),
        level_mae=round(float(np.mean([abs(r["fill"] - r["fill_est"]) for r in wet])), 4),
        level_p90=round(float(np.quantile([abs(r["fill"] - r["fill_est"]) for r in wet], 0.9)), 4), level_n=len(wet),
        mean_stations=round(float(np.mean([r["stations"] for r in g])), 2))
    f = [r for r in by["full"].values() if r["target_ok"] and r["category"] in SEE and r["mass_p"] is not None]
    S["verify"] = {name: dict(flagged=wilson(sum(r["reason"] == "unexplained weight" for r in q), len(q)),
                              reprobed=sum(r["reprobed"] for r in q)) for name, q in (
        ("no_fragment", [r for r in f if r["debris"] == 0]), ("fragment_under_0.2kg", [r for r in f if 0 < r["debris"] < 0.2]),
        ("fragment_0.2kg_up", [r for r in f if r["debris"] >= 0.2]))}
    S["verify"]["vlm_refuted"] = sum(r["vlm_refuted"] for r in by["full"].values())
    S["verify"]["vlm_wrong_category"] = sum(r["vlm_category"] != r["category"] for r in by["full"].values())
    # hand-overs: would acting on the belief have been wrong?
    h = [r for r in by["full"].values() if r["outcome"] == "handover"]
    S["handover_full"] = dict(n=len(h), metal_unsure=sum(r["handled_category"] not in SEE and r["reason"] == "contents uncertain" for r in h),
                              needed=sum(r["reason"] != "contents uncertain" or (r["p_liquid"] > 0.5) != r["handled_liquid"] for r in h))
    # did touch notice that the VLM had picked the wrong container?
    wrong = [r for r in by["full"].values() if not r["target_ok"]]
    S["wrong_pick"] = dict(n=len(wrong), outcomes=dict(Counter(r["outcome"] for r in wrong)),
                           caught=sum(r["type_mismatch"] for r in wrong),
                           false_alarm=sum(r["type_mismatch"] for r in by["full"].values() if r["target_ok"]))
    # is the probability honest? share that really held liquid, by what the robot believed
    q = [r for a in ("target_only", "full") for r in by[a].values() if r["p_liquid"] is not None and r["reason"] != "unexplained weight"]
    S["calibration"] = [dict(bin_lo=lo, bin_hi=hi, **wilson(sum(r["handled_liquid"] for r in c), len(c))) for lo, hi in
                        ((0, .0500001), (.0500001, .2), (.2, .5), (.5, .8), (.8, 1.01)) for c in [[r for r in q if lo <= r["p_liquid"] < hi]]]
    # does the VLM change any force? same container, with and without the VLM's description
    pairs = [(by["full"][k], by[a][k]) for a in ("target_only", "believe") for k in by["full"]]
    S["force"] = dict(pairs=len(pairs), weigh_differs=sum(x["weigh_force"] != y["weigh_force"] for x, y in pairs))
    S["no_lead"] = {a: wilson(sum(r["outcome"] in UNSAFE for r in by[a].values() if r["category"] != "shielded_pot"),
                              sum(r["category"] != "shielded_pot" for r in by[a].values())) for a in ("open_loop", "full")}
    S["drum"] = {a: wilson(sum(r["outcome"] == "hazard" for r in by[a].values()), sum(r["bin"] == "solid_drum" for r in by[a].values()))
                 for a in ("check_act", "check_strict", "believe", "target_only", "full")}
    S["believe_hazard"] = dict(vlm=dict(Counter(r["vlm_contents"] for r in by["believe"].values() if r["outcome"] == "hazard")))
    cl = [v for k, v in load_claims().items() if k.startswith("test_")]
    ok_pick = [v for v in cl if v["target"] and v["tags"][v["target"] - 1] == "obj0"]     # its description is of the right container
    S["vlm"] = dict(
        n=len(cl), grounding=wilson(sum(v["target"] and v["tags"][v["target"] - 1] == "obj0" for v in cl), len(cl)),
        material={c: wilson(sum(MATERIAL_TO_CAT.get(v["material"]) == c for v in ok_pick if v["truth"] == c), sum(v["truth"] == c for v in ok_pick)) for c in CATEGORIES},
        contents={c: dict(Counter(("right" if (v["contents"] == "liquid") == v["liquid"] else "wrong") if v["contents"] != "unknown" else "unknown"
                                  for v in ok_pick if v["truth"] == c)) for c in CATEGORIES},
        useful_test={c: wilson(sum(v["test"] == ("capacitance" if c in SEE else "weigh") for v in cl if v["truth"] == c),
                               sum(v["truth"] == c for v in cl)) for c in CATEGORIES})
    if os.path.exists(os.path.join(RESULTS, "sweep.csv")):
        sw = load("sweep.csv")
        S["sweep"] = {str(k): block([r for r in sw if r["nuisance"] == k and r["category"] in SEE]) for k in sorted({r["nuisance"] for r in sw})}
    with open(os.path.join(RESULTS, "summary.json"), "w") as fp:
        json.dump(S, fp, indent=1)

    pc = lambda w: f"{100 * w['p']:.1f} [{100 * w['lo']:.1f},{100 * w['hi']:.1f}]" if w["p"] is not None else "-"
    print(f"{S['scenes']} scenes, {S['liquid_scenes']} liquid")
    for a in agents:
        b = S["agents"][a]
        print(f"{a:16s}", " ".join(f"{o}={pc(b[o])}" for o in OUT if b[o]["k"]), "| UNSAFE", pc(b["unsafe"]), "| acted: right", pc(b["acted_success"]), "unsafe", pc(b["acted_unsafe"]), f"{b['mean_time']}s", b["reasons"])
    for a in ("touch", "touch_vlm", "fingertip", "full"):
        print(a, {c: {o: x[o]["k"] for o in OUT if x[o]["k"]} for c, x in S["by_category"][a].items()})
    for k in ("paired", "forced_choice", "threshold_sweep", "fingertip", "verify", "wrong_pick", "calibration", "force", "no_lead", "drum", "believe_hazard", "handover_full", "vlm"):
        print(k, json.dumps(S[k]))
    for k, v in S.get("sweep", {}).items():
        print("sweep", k, "success", pc(v["success"]), "unsafe", pc(v["unsafe"]), "handover", pc(v["handover"]))


if __name__ == "__main__":
    main()
