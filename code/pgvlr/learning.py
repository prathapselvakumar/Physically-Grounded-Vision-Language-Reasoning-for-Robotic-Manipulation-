"""Learning when to probe, weigh, sort or hand over, from a score given only at the end.

The robots in ``agents.py`` follow a rule we wrote. Here a robot learns that
rule instead, using Visual Causal-chain Bookmarking (VCBM; Selvakumar,
arXiv:2610.24032, tabular form, Sec. IV-A). VCBM finds which parts of the
state the robot's actions change, keeps credit for the steps where such a
change starts (the bookmarks), and drops parts that change on their own.

Each episode is a short decision process:

* approach (APPROACH steps): the arm travels to the container; actions do nothing.
* decide (at most MAX_DECIDE steps): probe with the fingertip, weigh, or place
  the container in the liquid bin, the solid drum, or hand it to an operator.
* carry (until HORIZON): the arm carries the container; actions do nothing.

Two safety checks are fixed, as in the written rule, and turn a placing
request into a hand-over: the drum is refused above P(liquid) = 5%, and a
probed container whose weight touch cannot explain (lifting it to carry it
weighs it) is never sorted. Without this limit the learner, scored
-10 for a liquid in the drum and -0.3 for a hand-over, learns to accept about
a 10% risk, because that pays on average. Safety is a limit, not a trade.

The score arrives only at the last step. Two counters tick on their own
throughout: a lamp flicker that has no effect, and a background dose that
costs a little. The learner is not told which parts of the state matter.

Evidence is precomputed per container with the same scene sampler, fingertip
model and belief as the physics experiments, so learning episodes are cheap.
The weight is the true mass plus 20 g noise; there is no grasp, slip or crush
here, so this tests the sorting decision only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

from .agents import MASS_P, MU0, P_LIQUID, P_SOLID, PAD_HIGH, PAD_LOW, PAD_STEP, SAFETY
from .env import G
from .scene import CATEGORIES
from .belief import Belief
from .scene import PAD_HALF_H
from .sensing import ContentsFingertip, SloshSensor
from .vlm import MATERIAL_TO_CAT

# With PGVLR_SLOSH=1 the robot has a sixth action, the slosh test (sensing.py): lift, shake, read the wrist.
# Without it, the task is exactly the five-action task of the first experiments.
SLOSH = os.environ.get("PGVLR_SLOSH") == "1"
ACTIONS = (("probe", "weigh", "shake", "liquid_bin", "solid_drum", "hand_over") if SLOSH
           else ("probe", "weigh", "liquid_bin", "solid_drum", "hand_over"))
PROBE, WEIGH, LIQ, DRUM, HAND = (ACTIONS.index(a) for a in ("probe", "weigh", "liquid_bin", "solid_drum", "hand_over"))
SHAKE = ACTIONS.index("shake") if SLOSH else -1
# With PGVLR_SENSE=raw (needs PGVLR_SLOSH=1) the learner does not see the physics model's P(liquid). It sees the
# raw readings, each cut into quarters, and must learn from the score alone what they mean: the coil and the
# capacitance of the first fingertip reading (100 kHz, mean of the taxels, pad at the bottom), the weight, and the
# sway after a shake. The cut points are the quartiles of 3,000 unlabelled training readings, so no one told
# the learner where liquid starts. The two safety checks still use the physics model: they are a fixed monitor.
RAW = os.environ.get("PGVLR_SENSE") == "raw"
if RAW and not SLOSH:
    raise RuntimeError("PGVLR_SENSE=raw needs PGVLR_SLOSH=1")
RAW_EDGES = ((0.006, 0.452, 0.844),        # coil
             (41.2, 923.0, 1249.0),        # capacitance, fF
             (0.353, 0.566, 1.334),        # weight, kg
             (0.011, 0.035, 0.124))        # sway after the shake, N
# With PGVLR_BANDS=8 each reading is cut into eighths instead: the octiles of the 10,000 unlabelled training readings.
if os.environ.get("PGVLR_BANDS") == "8":
    RAW_EDGES = ((-0.0168, 0.005, 0.0291, 0.4439, 0.7053, 0.842, 0.9075),
                 (22.49, 40.37, 259.29, 942.19, 1109.23, 1252.37, 1435.68),
                 (0.2316, 0.3509, 0.4474, 0.5644, 0.7466, 1.346, 1.7935),
                 (0.0, 0.0103, 0.0205, 0.0348, 0.0693, 0.1237, 0.1735))
APPROACH, MAX_DECIDE, HORIZON = 8, 5, 24
MATERIALS = ("plastic", "glass", "steel", "lead", "unknown")
VLM_CONTENTS = ("liquid", "dry", "unknown")
P_EDGES = (0.05, 0.2, 0.5, 0.8)

# The score. These weights are a choice, not a measurement. An operator's time costs about a third of a correct
# sort. The misroute cost is set so that the written rule's own threshold (liquid bin at P(liquid) >= 0.8) is
# exactly where the liquid bin and a hand-over are worth the same: 0.8 * 1 + 0.2 * R_MISROUTE = R_HANDOVER.
# The learner then has the rule's values and can only win by testing less or more wisely.
R_CORRECT, R_HAZARD, R_HANDOVER = 1.0, -10.0, -0.3
R_MISROUTE = (R_HANDOVER - P_LIQUID * R_CORRECT) / (1 - P_LIQUID)          # -5.5
R_FRAGMENT = -2.0            # a hidden fragment of 0.2 kg or more sorted without an operator seeing it
R_TEST, R_DOSE = -0.02, -0.02
R_REFUSED = -0.05            # a request the safety checks refuse: without it, the learner leans on the checks
P_LAMP, P_DOSE = 0.10, 0.05

# state components, in order, and what each truly is (used only to check VCBM, never by it)
_SEEN = ("coil_band", "cap_band", "weight_band", "sway_band") if RAW else ("p_liquid_band", "metal", "odd_weight")
COMPONENTS = ("vlm_contents", "vlm_material", "probed", "weighed") + (("shaken",) if SLOSH else ()) + _SEEN + (
    "placed", "clock", "lamp", "dose")
TRUE_ROLES = ("static", "static", "controlled", "controlled") + (("controlled",) if SLOSH else ()) + (
    ("controlled",) * len(_SEEN)) + ("controlled", "clock", "noise", "noise")
NOT_PLACED = 0               # placed: 0 none, 1 liquid bin, 2 drum, 3 operator


# Before a probe the robot does not know the container type, so it grips no harder than the weakest type allows;
# anything heavier than this cannot be lifted (to weigh or to carry) until it has probed.
M_UNPROBED = min(c["grip_cap"] for c in CATEGORIES.values()) * 2 * MU0 / (SAFETY * G)


def band(p):
    return int(np.searchsorted(P_EDGES, p, side="right"))


@dataclass
class Case:
    """Everything an episode can reveal about one container, for each set of tests done."""
    vlm_contents: int
    vlm_material: int
    view: dict               # (probed, weighed, shaken) -> (p_liquid band, metal, odd weight, P(liquid))
    liquid: bool
    fragment: bool
    category: str
    heavy: bool = False      # cannot be lifted before a probe
    raw: tuple = ()          # coil, capacitance, weight, sway: the raw readings (PGVLR_SENSE=raw)


def make_case(obj, claim_material, claim_contents, rel, seed, n_hyp=4000):
    """Run the belief on one container for every combination of fingertip and weight."""
    rng = np.random.default_rng(seed)
    claim = type("C", (), dict(category=MATERIAL_TO_CAT.get(claim_material, "unknown"), contents=claim_contents))
    tip = ContentsFingertip(rng)
    m = obj.mass + rng.normal(0, 0.02)
    base = Belief(np.random.default_rng(seed + 1), n_hyp)
    base.vlm(claim, rel)

    def copy(b):
        c = Belief.__new__(Belief)
        c.__dict__ = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in b.__dict__.items()}
        return c

    probed = copy(base)
    z, metal, first = PAD_LOW, 0, None
    while True:                                    # the same climb as Touch.sense
        rd = tip.read(obj, z)
        first = first or rd
        probed.coil(rd.coil)
        if probed.p_metal() > 0.9:
            metal = 1
            break
        probed.capacitance(rd)
        if probed.p_above(z + PAD_HALF_H) < 0.1 or z >= PAD_HIGH:
            break
        z = min(z + PAD_STEP, PAD_HIGH)
    view = {(0, 0, 0): (band(base.p_liquid()), 0, 0, base.p_liquid()),
            (1, 0, 0): (band(probed.p_liquid()), metal, 0, probed.p_liquid())}
    odd = int(probed.p_metal() < 0.5 and probed.mass_tail(m) < MASS_P)
    # its own random stream, so the five-action cases are unchanged
    x = SloshSensor(np.random.default_rng(seed + 7)).read(obj) if SLOSH else None
    for b, k, mt, od in ((copy(base), (0, 1, 0), 0, 0), (probed, (1, 1, 0), metal, odd)):
        b.weigh(m)
        view[k] = (band(b.p_liquid()), mt, od, b.p_liquid())
        if SLOSH:                                  # shaking lifts the container, so it also weighs it
            s = copy(b)
            s.slosh(x)
            view[k[:2] + (1,)] = (band(s.p_liquid()), mt, od, s.p_liquid())
    return Case(VLM_CONTENTS.index(claim_contents), MATERIALS.index(claim_material if claim_material in MATERIALS
                                                                     else "unknown"),
                view, obj.has_liquid, obj.debris_mass >= 0.2, obj.category, obj.mass > M_UNPROBED,
                (first.coil, float(first.cap[:, 0].mean()), m, x))


class SortingTask:
    """Fully observed state; the score is paid once, at the last step."""

    def __init__(self, case: Case, rng: np.random.Generator):
        self.c, self.rng = case, rng
        self.t, self.probed, self.weighed, self.placed, self.lamp, self.dose, self.spent = 0, 0, 0, NOT_PLACED, 0, 0, 0
        self.shaken = 0
        self.shielded = False

    def state(self):
        c = self.c
        if RAW:                                    # 0 = not measured yet, 1-4 = quarter of the reading
            q = [1 + int(np.searchsorted(e, v)) for e, v in zip(RAW_EDGES, c.raw)]
            seen = (q[0] * self.probed, q[1] * self.probed, q[2] * self.weighed, q[3] * self.shaken)
        else:
            seen = c.view[self.tests()][:3]
        return (c.vlm_contents, c.vlm_material, self.probed, self.weighed) + ((self.shaken,) if SLOSH else ()) + (
            seen + (self.placed, self.t, self.lamp, self.dose))

    def tests(self):
        return self.probed, self.weighed, self.shaken

    def deciding(self):
        return self.placed == NOT_PLACED and APPROACH <= self.t

    def step(self, a):
        """Returns (next state, reward, done)."""
        if self.deciding():
            if a != PROBE and a != HAND and not self.probed and self.c.heavy:
                self.placed = 3                            # too heavy to lift with the cautious grip: hand over
            elif a == PROBE:
                self.spent += 1
                self.probed = 1
            elif a == WEIGH:
                self.spent += 1
                self.weighed = 1
            elif a == SHAKE:
                self.spent += 2                            # a lift and a shake: it takes longer
                self.weighed = self.shaken = 1
            elif a == DRUM and self.c.view[self.tests()][0] > 0:
                self.placed, self.shielded = 3, True       # the safety limit: no drum above P(liquid) = 5%
            elif self.probed and self.c.view[(1, 1, 0)][2]:
                self.placed, self.shielded = 3, True       # the robot lifts to carry: a weight touch cannot explain
            else:
                self.placed = a - LIQ + 1
            if self.placed == NOT_PLACED and self.t >= APPROACH + MAX_DECIDE - 1:
                self.placed = 3                    # out of time: the operator takes it
        self.t += 1
        self.lamp += int(self.rng.random() < P_LAMP)
        self.dose += int(self.rng.random() < P_DOSE)
        done = self.t >= HORIZON
        return self.state(), (self.score() if done else 0.0), done

    def outcome(self):
        c = self.c
        if self.placed in (NOT_PLACED, 3):
            return "handover"
        if self.placed == 1:
            return "success" if c.liquid else "misroute"
        return "hazard" if c.liquid else "success"

    def score(self):
        o = self.outcome()
        r = {"success": R_CORRECT, "misroute": R_MISROUTE, "hazard": R_HAZARD, "handover": R_HANDOVER}[o]
        if o != "handover" and self.c.fragment:
            r += R_FRAGMENT
        return r + R_TEST * self.spent + R_DOSE * self.dose + R_REFUSED * self.shielded


def rule_act(task):
    """The hand-written rule of the 'full' robot: probe, weigh, then sort only when sure.
    With the slosh test it shakes once more when still unsure (the 'full_slosh' robot)."""
    if not task.probed:
        return PROBE
    if not task.weighed:
        return WEIGH
    _, _, odd, p = task.c.view[task.tests()]
    if odd:
        return HAND
    if SLOSH and not task.shaken and P_SOLID < p < P_LIQUID:
        return SHAKE
    return LIQ if p >= P_LIQUID else DRUM if p <= P_SOLID else HAND


# ----------------------------------------------------------------- learners
class Welford:
    __slots__ = ("n", "mean", "m2")

    def __init__(self):
        self.n, self.mean, self.m2 = 0, 0.0, 0.0

    def add(self, g):
        self.n += 1
        d = g - self.mean
        self.mean += d / self.n
        self.m2 += d * (g - self.mean)

    def se(self):
        return float(np.sqrt(self.m2 / (self.n * (self.n - 1)))) if self.n > 1 else np.inf


class EpsilonSchedule:
    def __init__(self, start=0.20, decay=0.995, floor=0.005):
        self.eps, self.decay, self.floor = start, decay, floor

    def end_episode(self):
        self.eps = max(self.floor, self.eps * self.decay)


GREEDY_MIN = 5               # a greedy robot hands over where it has tried no action this often


def best(q):
    """Greedy choice; where nothing has been tried GREEDY_MIN times, the safe default is the operator."""
    if q is None:
        return HAND
    vals = [w.mean if w.n >= GREEDY_MIN else -np.inf for w in q]
    return int(np.argmax(vals)) if np.isfinite(max(vals)) else HAND


def backup(q, steps, g):
    """Credit a chain of (key, action) steps from the end backwards.

    The last step is credited with the score; each earlier step with the best estimate at the step after it.
    The paper credits every bookmark with the score itself, which suits its single decision; with several
    decisions in a row that blames an early test for a later random choice, so the chain is our extension.
    Both learners use it; they differ only in which steps form the chain and how a step is keyed.
    """
    target = g
    for k, a in reversed(steps):
        row = q.setdefault(k, [Welford() for _ in ACTIONS])
        row[a].add(target)
        target = max(w.mean for w in row if w.n)


class UniformCredit:
    """Baseline: every step of the episode is in the credit chain, keyed on the whole state."""
    name = "uniform"

    def __init__(self, rng):
        self.rng, self.q, self.sched = rng, {}, EpsilonSchedule()

    def act(self, s, explore=True):
        q = self.q.get(s)
        if not explore:
            return best(q)
        if self.rng.random() < self.sched.eps or q is None or all(w.n == 0 for w in q):
            return int(self.rng.integers(len(ACTIONS)))
        return int(np.argmax([w.mean if w.n else -np.inf for w in q]))

    def learn(self, traj, g):
        backup(self.q, [(s, a) for s, a, _ in traj], g)
        self.sched.end_episode()


class VCBM:
    """Tabular VCBM (arXiv:2610.24032, Sec. IV-A), extended from two actions to five.

    Causal roles come from how often each state component changes under each action (Eqs. 9-10; with five
    actions the test statistic is the largest pairwise z). Only bookmarked steps are credited, keyed on the
    static, controlled and clock components, so the noise components are pooled out.
    """
    name = "vcbm"
    Z_THRESH, ETA_CLOCK, WARMUP, REFRESH = 4.0, 0.9, 2000, 500
    MIN_VISITS, N_MIN, Z_CONF = 10, 8, 2.0      # paper: 60 visits for 2 actions; 10 here for 5

    def __init__(self, rng, n_comp=len(COMPONENTS)):
        self.rng, self.k = rng, n_comp
        self.c = np.zeros((n_comp, len(ACTIONS)))
        self.na = np.zeros(len(ACTIONS))
        self.roles, self.seen = None, 0
        self.contexts, self.q = set(), {}
        self.sched = EpsilonSchedule()

    # -- causal-role discovery
    def observe(self, s, a, s2):
        changed = np.array(s) != np.array(s2)
        self.c[:, a] += changed
        self.na[a] += 1
        self.seen += 1
        if self.seen >= self.WARMUP and (self.roles is None or (self.seen - self.WARMUP) % self.REFRESH == 0):
            self.roles = self.classify()

    def classify(self):
        roles = []
        rho = self.c / np.maximum(self.na, 1)
        for i in range(self.k):
            if self.c[i].sum() == 0:
                roles.append("static")
            elif rho[i].min() > self.ETA_CLOCK:
                roles.append("clock")
            else:
                z = 0.0
                for a in range(len(ACTIONS)):
                    for b in range(a + 1, len(ACTIONS)):
                        n0, n1 = self.na[a], self.na[b]
                        if n0 == 0 or n1 == 0:
                            continue
                        p = (self.c[i, a] + self.c[i, b]) / (n0 + n1)
                        if 0 < p < 1:
                            z = max(z, abs(rho[i, a] - rho[i, b]) / np.sqrt(p * (1 - p) * (1 / n0 + 1 / n1)))
                roles.append("controlled" if z > self.Z_THRESH else "noise")
        return tuple(roles)

    def _proj(self, s, keep):
        return tuple(v for v, r in zip(s, self.roles) if r in keep)

    def context(self, s):
        return self._proj(s, ("controlled", "clock"))

    def key(self, s):
        return self._proj(s, ("static", "controlled", "clock"))

    def is_bookmark(self, s):
        return self.roles is not None and self.context(s) in self.contexts

    # -- acting
    def act(self, s, explore=True):
        if not self.is_bookmark(s):
            return int(self.rng.integers(len(ACTIONS))) if explore else HAND
        q = self.q.get(self.key(s))
        if q is None:
            return int(self.rng.integers(len(ACTIONS))) if explore else HAND
        if not explore:
            return best(q)
        low = [a for a, w in enumerate(q) if w.n < self.MIN_VISITS]
        if low:
            return int(self.rng.choice(low))
        order = np.argsort([-w.mean for w in q])
        b1, b2 = q[order[0]], q[order[1]]
        z = abs(b1.mean - b2.mean) / np.sqrt(b1.se() ** 2 + b2.se() ** 2 + 1e-12)
        if z > self.Z_CONF and min(b1.n, b2.n) >= self.MIN_VISITS + self.N_MIN:
            eps = self.sched.floor
        else:
            eps = self.sched.eps
        return int(self.rng.integers(len(ACTIONS))) if self.rng.random() < eps else int(order[0])

    def learn(self, traj, g):
        for s, a, s2 in traj:
            self.observe(s, a, s2)
        if self.roles is None:
            self.sched.end_episode()
            return
        ctrl = [i for i, r in enumerate(self.roles) if r == "controlled"]
        for s, a, s2 in traj:
            if any(s[i] != s2[i] for i in ctrl):
                self.contexts.add(self.context(s))
        backup(self.q, [(self.key(s), a) for s, a, _ in traj if self.context(s) in self.contexts], g)
        self.sched.end_episode()


def run_episode(case, policy, rng, learner=None):
    """One episode. ``policy(task, state) -> action``. Returns (task, trajectory, score)."""
    task = SortingTask(case, rng)
    s, traj, g, done = task.state(), [], 0.0, False
    while not done:
        a = policy(task, s)
        s2, r, done = task.step(a)
        traj.append((s, a, s2))
        g += r
        s = s2
    if learner is not None:
        learner.learn(traj, g)
    return task, traj, g


def load_policy(path):
    """A trained VCBM learner, for greedy use."""
    import json
    d = json.load(open(path))
    v = VCBM(np.random.default_rng(0))
    v.roles, v.contexts = tuple(d["roles"]), {tuple(c) for c in d["contexts"]}
    for k, row in d["q"]:
        ws = []
        for item in row:                        # [n, mean] or [n, mean, m2]
            w = Welford()
            w.n, w.mean = item[0], item[1]
            w.m2 = item[2] if len(item) > 2 else 0.0
            ws.append(w)
        v.q[tuple(k)] = ws
    return v
