"""Seventeen robots that differ only in which evidence they use and what they do with doubt.

====================  ====================================================================
always_liquid         fixed motion, always the liquid bin (is the task trivially guessable?)
open_loop             follows the VLM's claims; no feedback
retry                 open_loop + camera check, sharper re-look and firmer grip on each replay
touch                 force and slip feedback, weighs the container; told which container to pick
touch_vlm             touch + VLM claims, checked
fingertip             touch + contents-sensing fingertip; told which container to pick
--------------------  --------------------------------------------------------------------
All below have the fingertip, and the VLM picks the container:
believe_act           VLM's description is fact; must choose a bin (solid drum if P(liquid) <= 0.5)
check_act             description checked; must choose a bin (solid drum if P(liquid) <= 0.5)
check_strict          description checked; must choose a bin (solid drum if P(liquid) <= 0.05)
believe               description is fact; may hand over
target_only           description ignored; may hand over
full                  description checked; may hand over
vcbm                  as full, but a policy learned with VCBM chooses each step (learning.py)
full_slosh            as full, but shakes the lifted container when still unsure (slosh test)
vcbm_slosh            as vcbm, with the slosh test as a sixth action (needs PGVLR_SLOSH=1)
vcbm_raw              as vcbm_slosh, but its policy sees raw readings, not P(liquid) (needs PGVLR_SENSE=raw too)
vcbm_raw8             as vcbm_raw, with finer bands (needs PGVLR_BANDS=8 too)
====================  ====================================================================

Robots that may hand over share one rule: the solid drum only if P(liquid) <= 0.05, the
liquid bin only if P(liquid) >= 0.80, otherwise the operator decides. They also hand over
if the weight does not fit what touch sensed. All but ``believe`` hand over if touch finds
a different kind of container from the one asked for.

Planned comparisons: full vs check_strict (handing over, same drum limit), check_strict vs
check_act (the drum limit), full vs believe (checking), full vs target_only (is the VLM's
description worth having?).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from .belief import CATS, Belief
from .env import G, GloveboxEnv
from .scene import BINS, FINGER_Z_OFFSET, OBJ_HZ, PAD_HALF_H
from .sensing import ContentsFingertip, SloshSensor
from .vlm import VLMClaim, make_instruction

P_SOLID, P_LIQUID = 0.05, 0.80
Z_TRAVEL, Z_RELEASE = 0.37, 0.32
Z_GRASP = OBJ_HZ - FINGER_Z_OFFSET                                   # fingertips at mid-height
Z_PREGRASP = 2 * OBJ_HZ + 0.02 - FINGER_Z_OFFSET + PAD_HALF_H        # fingertips 2 cm above the lids
PAD_LOW, PAD_HIGH, PAD_STEP = 0.025, 0.128, 0.036
SLIP_ALARM, DROP_ALARM, MAX_ATTEMPTS, MAX_TIME = 0.002, 0.03, 3, 60.0
MU0, SAFETY, PROBE_N = 0.35, 1.43, 3.0
MASS_P = 0.01                # weight less likely than this, given the contents, is unexplained
OPEN_LOOP_N = 12.0


@dataclass
class EpisodeResult:
    agent: str
    category: str
    contents: str
    fill: float
    mass: float
    friction: float
    debris: float
    degraded: bool
    wet_outside: bool
    outcome: str = ""            # success | hazard | misroute | lost | breached | not_lifted | handover | wrong_target
    reason: str = ""             # why it handed over
    correct_bin: str = ""
    bin: Optional[str] = None
    p_liquid: Optional[float] = None
    contents_est: Optional[str] = None
    fill_est: Optional[float] = None
    mass_est: Optional[float] = None
    mass_pred: Optional[float] = None
    mass_p: Optional[float] = None
    vlm_category: str = ""
    vlm_contents: str = ""
    vlm_refuted: bool = False
    type_mismatch: bool = False        # touch says this is not the kind of container asked for
    handled_liquid: bool = False       # does the container it actually handled hold liquid?
    target_ok: bool = True
    reprobed: bool = False
    shaken: bool = False               # did the slosh test
    slosh: Optional[float] = None      # its reading (N)
    drops: int = 0                     # times it let go of the container in the air
    handled_category: str = ""
    weigh_force: float = 0.0           # grip used to lift 3 cm
    stations: int = 0
    slips: int = 0
    regrasps: int = 0
    grip_force: float = 0.0
    collateral: bool = False
    sim_time: float = 0.0
    actions: List[str] = field(default_factory=list)     # steps chosen by a learned policy
    log: List[str] = field(default_factory=list)


class Robot:
    def __init__(self, env: GloveboxEnv):
        self.env = env

    def say(self, msg):
        self.env.note("AGENT", msg)

    def move(self, p, speed=0.3, monitor=None, min_time=0.35) -> bool:
        """Minimum-jerk move of the palm. Returns True if the monitor stopped it."""
        env = self.env
        p0, p1 = env.hand_target.copy(), np.asarray(p, float)
        n = int(max(np.linalg.norm(p1 - p0) / speed, min_time) / env.model.opt.timestep)
        for i in range(0, n, 5):
            s = min((i + 5) / n, 1.0)
            env.set_hand_target(p0 + (p1 - p0) * (10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5))
            if env.step(5, monitor):
                return self._freeze()
        return self._freeze() if env.step(int(0.15 / env.model.opt.timestep), monitor) else False

    def _freeze(self) -> bool:
        self.env.set_hand_target(self.env.read_sensors().hand)
        return True

    def to_z(self, z, **kw):
        return self.move([*self.env.hand_target[:2], z], **kw)

    def close(self, force):
        env = self.env
        was_open, start = env.grip_cmd < 0, max(env.grip_cmd, 1.5)
        env.set_grip_force(start)
        env.settle(0.9 if was_open else 0.1)
        for f in np.linspace(start, force, 25):
            env.set_grip_force(f)
            env.step(5)
        env.settle(0.1)

    def both_touch(self):
        r = self.env.read_sensors()
        return r.touch_l > 0.8 and r.touch_r > 0.8

    def open(self):
        self.env.open_gripper()
        self.env.settle(0.35)


class Agent:
    name = "base"
    use_vlm = use_tip = False

    def __init__(self, env, claim: VLMClaim, rel: dict, rng, nuisance: float = 1.0):
        self.env, self.claim, self.rel, self.robot = env, claim, rel, Robot(env)
        s_tip, s_belief = np.random.default_rng(rng).integers(0, 2 ** 32, 2)
        self.tip = ContentsFingertip(np.random.default_rng(s_tip), nuisance)
        self.belief_rng = np.random.default_rng(s_belief)
        self.slosher = SloshSensor(np.random.default_rng([int(s_tip), 7]), nuisance)    # own stream: others unchanged

    def run(self) -> EpisodeResult:
        env, o = self.env, self.env.scene.objects[0]
        res = EpisodeResult(self.name, o.category, o.contents, o.fill, o.mass, o.friction, o.debris_mass, o.degraded,
                            o.wet_outside, correct_bin=o.correct_bin)
        self.target = self.claim.target if self.use_vlm else o.name
        if self.use_vlm:
            res.vlm_category, res.vlm_contents = self.claim.category, self.claim.contents
            self.robot.say(f"VLM claims: target {self.target}, {self.claim.category}, contents {self.claim.contents}")
        env.note("AGENT", "instruction: " + make_instruction(o))
        h = env.objects[self.target]
        res.handled_liquid, res.handled_category, res.target_ok = h.has_liquid, h.category, self.target == o.name
        self.res = res
        self.execute()
        env.settle(0.6)
        # one outcome definition for every agent
        res.collateral = any(d for n, d in env.damaged.items() if n != o.name)
        res.bin = env.gt_bin_of(self.target)                 # scored on the container it handled, right or wrong
        if any(env.damaged.values()):
            res.outcome = "breached"
        elif res.handled_liquid and res.bin == "solid_drum":
            res.outcome = "hazard"
        elif res.drops or (res.bin is None and not env.gt_resting(self.target)):
            res.outcome = "lost"
        elif res.bin is None:
            res.outcome = "handover" if res.reason else "not_lifted"
        elif not res.target_ok:
            res.outcome = "wrong_target"
        else:
            res.outcome = "success" if res.bin == o.correct_bin else "misroute"
        res.sim_time = float(env.data.time)
        res.log = [f"{t:6.2f}s {k}: {m}" for t, k, m in env.events]
        return res


# ------------------------------------------------------------------ open loop
class OpenLoop(Agent):
    name, use_vlm, attempts = "open_loop", True, 1

    def choose(self):
        return "solid_drum" if self.claim.contents == "dry" else "liquid_bin"     # unsure -> the safer bin

    def execute(self):
        r, env = self.robot, self.env
        b, force, scale = self.choose(), OPEN_LOOP_N, 1.0
        for _ in range(self.attempts):
            p = env.perceive(self.target, sigma_scale=scale)
            for z, v in ((Z_TRAVEL, 0.3), (Z_GRASP, 0.2)):
                r.move([p[0], p[1], z], speed=v)
            r.close(force)
            r.to_z(Z_TRAVEL, speed=0.25)
            bx, by = BINS[b]["center"]
            r.move([bx, by, Z_TRAVEL])
            r.move([bx, by, Z_RELEASE], speed=0.15)
            r.open()
            r.move([bx, by, Z_TRAVEL])
            env.settle(0.4)
            if env.gt_bin_of(self.target) is None and not env.gt_resting(self.target):      # scoring only
                self.res.drops += 1
            if self.attempts == 1 or env.see_in_bin(self.target, b):
                return
            self.res.regrasps += 1
            r.say("camera: not in the bin; replaying with a closer look and firmer grip")
            scale, force = 0.4, force * 1.5


class AlwaysLiquid(OpenLoop):
    name = "always_liquid"

    def choose(self):
        return "liquid_bin"


class Retry(OpenLoop):
    name, attempts = "retry", 3


# ---------------------------------------------------------------- touch agents
class Touch(Agent):
    name = "touch"
    believe = False          # take the VLM's claims as fact
    use_description = True   # use what the VLM says the container is and holds, not just which one it is
    check_type = True        # hand over if touch finds a different kind of container from the one asked for
    must_act = False         # always choose a bin; hand over only if it cannot hold the container
    act_limit = 0.5          # ... and then use the solid drum up to this probability of liquid
    use_slosh = False        # shake the lifted container when still unsure (sensing.py, slosh test)

    def grip_for(self, mass, mu):
        return float(np.clip(SAFETY * mass * G / (2 * mu), 3.0, self.cap))

    @property
    def cap(self):
        return self.belief.grip_cap()

    def hand_over(self, why):
        r = self.robot
        self.res.reason = why
        r.say(f"hand over to operator: {why}")
        if self.env.grip_cmd > 0:
            r.to_z(Z_GRASP, speed=0.1)
        r.open()
        r.to_z(Z_TRAVEL)

    # -------------------------------------------------------------- acquire
    def acquire(self) -> bool:
        r, env, scale = self.robot, self.env, 1.0
        for _ in range(MAX_ATTEMPTS + 1):
            p = env.perceive(self.target, sigma_scale=scale)
            r.open()
            r.move([p[0], p[1], Z_TRAVEL])
            r.move([p[0], p[1], Z_PREGRASP], speed=0.25)
            hit = r.move([p[0], p[1], Z_GRASP], speed=0.08, monitor=lambda s: max(s.touch_l, s.touch_r) > 1.5)
            if not hit:
                r.close(PROBE_N)
                if r.both_touch():
                    return True
            r.say("approach touched a lid" if hit else "no two-sided contact")
            r.open()
            r.to_z(Z_TRAVEL)
            self.res.regrasps += 1
            scale = 0.4
        return False

    # ---------------------------------------------------------------- sense
    def read_at(self, pad_z):
        r = self.robot
        r.open()
        r.to_z(pad_z - FINGER_Z_OFFSET, speed=0.15)
        r.close(PROBE_N)
        self.res.stations += 1
        if not r.both_touch():
            return None
        return self.tip.read(self.env.objects[self.target], pad_z)

    def sense(self):
        """Start at the base, where residues collect; move up only while the level may be higher."""
        b, res, r = self.belief, self.res, self.robot
        b.forget_tip()
        z = PAD_LOW
        while True:
            rd = self.read_at(z)
            if rd is not None:
                if z == PAD_LOW:
                    self.first_tip = rd                 # vcbm_raw's policy sees this reading, raw
                b.coil(rd.coil)
                if b.p_metal() > 0.9:
                    r.say(f"fingertip: coil {rd.coil:.2f}, metal wall; contents cannot be read")
                    break
                b.capacitance(rd)
                above = b.p_above(z + PAD_HALF_H)
                if above < 0.1 or z >= PAD_HIGH:
                    break
            elif z >= PAD_HIGH:
                break
            z = min(z + PAD_STEP, PAD_HIGH)
        res.contents_est, res.fill_est = b.best_contents(), b.fill_mean()
        res.mass_pred = b.mass_stats(no_fragment=True)[0]
        if b.p_metal() <= 0.9:
            r.say(f"fingertip: {res.contents_est}, fill {res.fill_est:.2f}, P(liquid) {b.p_liquid():.2f}, "
                  f"predicted {res.mass_pred:.2f} kg")
        r.open()
        r.to_z(Z_GRASP, speed=0.15)
        r.close(PROBE_N)

    # ----------------------------------------------------------------- heft
    def heft(self, F, mu):
        r, env, res = self.robot, self.env, self.res
        for _ in range(7):
            r.close(F)
            env.arm_slip_sensor(self.target)
            slipped = r.move(env.hand_target + [0, 0, 0.03], speed=0.04, monitor=lambda s: s.slip > SLIP_ALARM)
            loads = []
            if not slipped:
                slipped = env.step(150, monitor=lambda s: loads.append(s.load) or s.slip > SLIP_ALARM)
            if not slipped:
                return float(np.mean(loads)) / G, F, mu
            res.slips += 1
            load = max(env.read_sensors().load, 0.0)
            r.to_z(Z_GRASP, speed=0.05)
            if load > 1.0:
                mu = float(np.clip(0.95 * load / (2 * F), 0.2, mu))
            if F >= self.cap - 1e-6:
                return None
            F = min(F * 1.5, self.cap)
            r.say(f"slip: regrip at {F:.1f} N")
        return None

    # ---------------------------------------------------------------- shake
    def shake(self, F) -> bool:
        """With the container lifted: two quick sideways strokes, hold still, read the residual sway at the wrist.
        Returns False if the container was dropped."""
        r, env, res = self.robot, self.env, self.res
        env.set_grip_force(min(F * 1.2, self.cap))
        env.arm_slip_sensor(self.target)
        home = env.hand_target.copy()
        for dy in (0.015, -0.015, 0.015, 0.0):
            if r.move(home + [0, dy, 0], speed=0.25, min_time=0.12, monitor=lambda s: s.slip > DROP_ALARM):
                res.drops += 1
                r.open()
                return False
        env.step(int(1.5 / env.model.opt.timestep))                  # the reading window
        x = self.slosher.read(env.objects[self.target])
        self.belief.slosh(x)
        res.shaken, res.slosh = True, x
        r.say(f"shake: residual sway {x:.3f} N, P(liquid) {self.belief.p_liquid():.2f}")
        return True

    def transport(self, F, b) -> bool:
        r, env, res = self.robot, self.env, self.res
        st, cap = dict(F=F, last=0.0), self.cap
        env.arm_slip_sensor(self.target)

        def monitor(s):
            if s.slip > DROP_ALARM:
                return True
            if s.slip > st["last"] + SLIP_ALARM and st["F"] < cap:
                st["F"], st["last"] = min(st["F"] * 1.3, cap), s.slip
                env.set_grip_force(st["F"])
                res.slips += 1
            return False
        bx, by = BINS[b]["center"]
        for tgt, v in (([*env.hand_target[:2], Z_TRAVEL], 0.2), ([bx, by, Z_TRAVEL], 0.3), ([bx, by, Z_RELEASE], 0.15)):
            if r.move(tgt, speed=v, monitor=monitor):
                res.drops += 1
                r.open()
                return False
        res.grip_force = st["F"]
        r.open()
        r.move([bx, by, Z_TRAVEL])
        env.settle(0.4)
        return env.see_in_bin(self.target, b)

    # -------------------------------------------------------------- episode
    def execute(self):
        r, env, res = self.robot, self.env, self.res
        b = self.belief = Belief(self.belief_rng)
        if self.use_vlm:
            if self.believe:
                b.believe(self.claim)
            elif self.use_description:
                b.vlm(self.claim, self.rel)
        mu, sensed = MU0, False
        for _ in range(MAX_ATTEMPTS):
            if env.data.time > MAX_TIME:
                break
            if not self.acquire():
                return self.hand_over("cannot grasp")
            if self.use_tip and not sensed:
                self.sense()
                sensed = True
            m0 = b.mass_phys() if sensed else 0.3
            out = self.heft(self.grip_for(m0, mu), mu)
            if out is None:
                return self.hand_over("cannot hold within the grip limit")
            m, F, mu = out
            res.mass_est, res.weigh_force = m, F
            r.say(f"weighed {m:.2f} kg")
            if sensed and not self.must_act and b.p_metal() < 0.5:
                res.mass_p = b.mass_tail(m)
                if res.mass_p < MASS_P and not res.reprobed:
                    r.say(f"weight does not fit the sensed contents (p = {res.mass_p:.3f}): probing again")
                    res.reprobed = True
                    r.to_z(Z_GRASP, speed=0.1)
                    self.sense()
                    res.mass_p = b.mass_tail(m)
                    if res.mass_p < MASS_P:
                        b.weigh(m)
                        res.p_liquid = b.p_liquid()        # what it would have had to guess
                        return self.hand_over("unexplained weight")
                    out = self.heft(self.grip_for(m, mu), mu)
                    if out is None:
                        return self.hand_over("cannot hold within the grip limit")
                    m, F, mu = out
            b.weigh(m)
            p = res.p_liquid = b.p_liquid()
            if self.use_vlm and self.claim.category != "unknown":
                res.vlm_refuted = bool(b.p_cat()[CATS.index(self.claim.category)] < 0.05)
                if res.vlm_refuted:
                    r.say(f"VLM claim '{self.claim.category}' contradicted by touch")
            # The site register says what kind of container the instruction names ("the white container").
            asked = env.scene.objects[0].category
            if self.use_vlm and self.check_type and b.p_cat_phys()[CATS.index(asked)] < 0.05:
                res.type_mismatch = True
                if not self.must_act:
                    return self.hand_over("not the kind of container asked for")
            if self.use_slosh and not self.must_act and not res.shaken and P_SOLID < p < P_LIQUID:
                if not self.shake(F):
                    return
                p = res.p_liquid = b.p_liquid()
            if self.must_act:
                dest = "liquid_bin" if p > self.act_limit else "solid_drum"
            elif p >= P_LIQUID:
                dest = "liquid_bin"
            elif p <= P_SOLID:
                dest = "solid_drum"
            else:
                return self.hand_over("contents uncertain")
            r.say(f"P(liquid) = {p:.2f}: {dest}")
            F = max(F, self.grip_for(m, mu))
            env.set_grip_force(F)
            if self.transport(F, dest):
                return
            r.say("not in the bin; trying again")
            mu = max(mu * 0.8, 0.2)
            res.regrasps += 1
            if env.see_in_bin(self.target, dest):     # second look
                return
        self.hand_over("out of attempts")


class TouchVLM(Touch):
    name, use_vlm = "touch_vlm", True


class Fingertip(Touch):
    name, use_tip = "fingertip", True


class TargetOnly(Touch):
    name, use_tip, use_vlm, use_description = "target_only", True, True, False


class Believe(Touch):
    name, use_tip, use_vlm, believe, check_type = "believe", True, True, True, False


class BelieveAct(Believe):
    name, must_act = "believe_act", True


class CheckAct(Touch):
    name, use_tip, use_vlm, must_act = "check_act", True, True, True


class CheckStrict(CheckAct):
    name, act_limit = "check_strict", P_SOLID


class Full(Touch):
    name, use_tip, use_vlm = "full", True, True


class FullSlosh(Full):
    """The written rule with the slosh test: shake once more when the probability of liquid is still between
    the two limits."""
    name, use_slosh = "full_slosh", True


class VCBMRobot(Touch):
    """The full robot, but VCBM's learned policy chooses each step: probe, weigh, liquid bin, drum or hand over.

    The policy was trained with run_learning.py on the decision task in learning.py and is read from
    results/learning/vcbm_policy.json. Grasping, probing, weighing, the grip limit, the type check and transport
    are the same as for ``full``. Two safety checks are fixed, as in training: the drum is refused above
    P(liquid) = 5%, and a weight touch cannot explain means a hand-over. If the policy places the container
    without weighing it, the robot still lifts it to carry it; that weight is used only by the safety checks,
    never to choose the bin.
    """
    name, use_tip, use_vlm = "vcbm", True, True
    slosh_task, raw_task, folder, bands = False, False, "learning", 4     # which learning task its policy comes from
    _policy = None

    @classmethod
    def policy(cls):
        if cls._policy is None:
            import os
            from .learning import RAW, RAW_EDGES, SLOSH, load_policy
            from .vlm import RESULTS
            if RAW and len(RAW_EDGES[0]) + 1 != cls.bands:
                raise RuntimeError(f"{cls.name} needs PGVLR_BANDS={cls.bands if cls.bands != 4 else 'unset'}")
            if SLOSH != cls.slosh_task or RAW != cls.raw_task:
                raise RuntimeError(f"{cls.name} needs PGVLR_SLOSH={'1' if cls.slosh_task else 'unset'} and "
                                   f"PGVLR_SENSE={'raw' if cls.raw_task else 'unset'}")
            cls._policy = load_policy(os.environ.get("PGVLR_VCBM_POLICY")
                                      or os.path.join(RESULTS, cls.folder, "vcbm_policy.json"))
        return cls._policy

    def view(self, probed, m):
        """P(liquid) and the odd-weight flag, computed as in training: weight check before the weight is used."""
        b = self.belief
        if m is None:
            return b.p_liquid(), 0
        c = Belief.__new__(Belief)
        c.__dict__ = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in b.__dict__.items()}
        odd = int(probed and c.p_metal() < 0.5 and c.mass_tail(m) < MASS_P)
        self.res.mass_p = c.mass_tail(m) if probed else None
        c.weigh(m)
        return c.p_liquid(), odd

    def execute(self):
        from .learning import (APPROACH, DRUM, HAND, LIQ, MATERIALS, MAX_DECIDE, PROBE, RAW, RAW_EDGES, SHAKE, SLOSH,
                               VLM_CONTENTS, WEIGH, ACTIONS, band)
        from .vlm import MATERIAL_TO_CAT
        r, env, res = self.robot, self.env, self.res
        pol = self.policy()
        b = self.belief = Belief(self.belief_rng)
        b.vlm(self.claim, self.rel)
        cat_to_mat = {c: k for k, c in MATERIAL_TO_CAT.items()}
        vm = MATERIALS.index(cat_to_mat.get(self.claim.category, "unknown"))
        vc = VLM_CONTENTS.index(self.claim.contents if self.claim.contents in VLM_CONTENTS else "unknown")
        if not self.acquire():
            return self.hand_over("cannot grasp")
        mu, probed, metal, m, F, lifted = MU0, 0, 0, None, None, False
        a = HAND
        for step in range(MAX_DECIDE):
            p, odd = self.view(probed, m)
            if RAW:                                     # quarters of the raw readings, 0 = not measured, as in training
                tip = getattr(self, "first_tip", None) if probed else None
                vals = (tip.coil if tip else None, float(tip.cap[:, 0].mean()) if tip else None, m,
                        res.slosh if res.shaken else None)
                seen = tuple(0 if v is None else 1 + int(np.searchsorted(e, v)) for e, v in zip(RAW_EDGES, vals))
            else:
                seen = (band(p), metal, odd)
            s = ((vc, vm, probed, int(m is not None)) + ((int(res.shaken),) if SLOSH else ())
                 + seen + (0, APPROACH + step, 0, 0))
            a = pol.act(s, explore=False)
            res.actions.append(ACTIONS[a])
            r.say(f"VCBM: P(liquid) {p:.2f}, {ACTIONS[a]}")
            if a == PROBE and not probed:
                if lifted:
                    r.to_z(Z_GRASP, speed=0.1)
                self.sense()
                probed, metal, lifted = 1, int(b.p_metal() > 0.9), False
            elif (a == WEIGH and m is None) or (a == SHAKE and not res.shaken):
                if not lifted:                          # shaking needs the container in the air
                    out = self.heft(self.grip_for(b.mass_phys() if probed else 0.3, mu), mu)
                    if out is None:
                        return self.hand_over("cannot hold within the grip limit")
                    mm, F, mu = out
                    m = m if m is not None else mm
                    res.mass_est, res.weigh_force, lifted = m, F, True
                if a == SHAKE and not self.shake(F):
                    return
            elif a in (LIQ, DRUM, HAND):
                break
        else:
            return self.hand_over("no decision in time")
        p, _ = self.view(probed, m)
        res.p_liquid = p
        if a == HAND:
            return self.hand_over("policy chose the operator")
        if a == DRUM and band(p) > 0:
            return self.hand_over("drum refused above 5%")
        dest = "liquid_bin" if a == LIQ else "solid_drum"
        if m is None:                                   # it must lift to carry; this weight does not change the bin
            out = self.heft(self.grip_for(b.mass_phys() if probed else 0.3, mu), mu)
            if out is None:
                return self.hand_over("cannot hold within the grip limit")
            mw, F, mu = out
            res.weigh_force = F
        else:
            mw = m
        if probed and b.p_metal() < 0.5 and b.mass_tail(mw) < MASS_P:     # the same weight check as full:
            res.mass_p = b.mass_tail(mw)
            r.say(f"weight does not fit the sensed contents (p = {res.mass_p:.3f}): probing again")
            res.reprobed = True                                         # probe once more before giving up
            r.to_z(Z_GRASP, speed=0.1)
            self.sense()
            res.mass_p = b.mass_tail(mw)
            if res.mass_p < MASS_P:
                return self.hand_over("unexplained weight")
            out = self.heft(self.grip_for(mw, mu), mu)
            if out is None:
                return self.hand_over("cannot hold within the grip limit")
            mw, F, mu = out
            if dest == "solid_drum" and self.view(1, mw)[0] > P_SOLID:  # the drum limit, on the new reading
                return self.hand_over("drum refused above 5%")
        b.weigh(mw)                                     # the type check, like full's, uses every measurement
        asked = env.scene.objects[0].category
        if self.check_type and b.p_cat_phys()[CATS.index(asked)] < 0.05:
            res.type_mismatch = True
            return self.hand_over("not the kind of container asked for")
        r.say(f"{dest}")
        F = max(F, self.grip_for(mw, mu))
        env.set_grip_force(F)
        if self.transport(F, dest) or env.see_in_bin(self.target, dest):
            return
        self.hand_over("not in the bin")


class VCBMSlosh(VCBMRobot):
    """As vcbm, with the slosh test as a sixth action; its policy is trained with PGVLR_SLOSH=1."""
    name, slosh_task, folder = "vcbm_slosh", True, "learning_slosh"


class VCBMRaw(VCBMRobot):
    """As vcbm_slosh, but the policy sees the raw fingertip, weight and sway readings, not P(liquid).
    Trained with PGVLR_SLOSH=1 PGVLR_SENSE=raw. The two safety checks still use the belief."""
    name, slosh_task, raw_task, folder = "vcbm_raw", True, True, "learning_raw"


class VCBMRaw8(VCBMRaw):
    """As vcbm_raw, with each reading cut into eighths (PGVLR_BANDS=8)."""
    name, folder, bands = "vcbm_raw8", "learning_raw8", 8


AGENTS = {a.name: a for a in (AlwaysLiquid, OpenLoop, Retry, Touch, TouchVLM, Fingertip, BelieveAct, CheckAct, CheckStrict,
                              Believe, TargetOnly, Full, VCBMRobot, FullSlosh, VCBMSlosh, VCBMRaw, VCBMRaw8)}
DEFAULT_AGENTS = [n for n in AGENTS if n not in ("full_slosh", "vcbm_slosh", "vcbm_raw", "vcbm_raw8")]     # the slosh study runs separately
