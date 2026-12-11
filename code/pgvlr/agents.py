"""Eight agents that differ only in which evidence they use and what they do with doubt.

====================  ====================================================================
always_liquid         fixed motion, always the liquid bin (is the task trivially guessable?)
open_loop             follows the VLM's claims; no feedback
retry                 open_loop + camera check, sharper re-look and firmer grip on each replay
touch                 force and slip feedback, weighs the container; no VLM claims
touch_vlm             touch + VLM claims
fingertip             touch + contents-sensing fingertip; no VLM claims
fingertip_trust       fingertip + VLM claims taken as fact; never questions the contents
full                  fingertip + VLM claims as hypotheses: verify, re-probe, or hand over
====================  ====================================================================

All touch agents share one commit rule: the solid drum only if P(liquid) <= 0.05,
the liquid bin only if P(liquid) >= 0.80, otherwise hand over to the operator.
Thresholds were fixed before the experiment and are asymmetric because liquid in
the solid drum is the hazardous error.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from .belief import Belief
from .env import G, GloveboxEnv
from .scene import BINS, FINGER_Z_OFFSET, OBJ_HZ, PAD_HALF_H
from .sensing import ContentsFingertip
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
    outcome: str = ""            # success | hazard | misroute | lost | breached | handover | wrong_target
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
    reprobed: bool = False
    stations: int = 0
    slips: int = 0
    regrasps: int = 0
    grip_force: float = 0.0
    collateral: bool = False
    sim_time: float = 0.0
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

    def run(self) -> EpisodeResult:
        env, o = self.env, self.env.scene.objects[0]
        res = EpisodeResult(self.name, o.category, o.contents, o.fill, o.mass, o.friction, o.debris_mass, o.degraded,
                            o.wet_outside, correct_bin=o.correct_bin)
        self.target = self.claim.target if self.use_vlm else o.name
        if self.use_vlm:
            res.vlm_category, res.vlm_contents = self.claim.category, self.claim.contents
            self.robot.say(f"VLM claims: target {self.target}, {self.claim.category}, contents {self.claim.contents}")
        env.note("AGENT", "instruction: " + make_instruction(o))
        self.res = res
        self.execute()
        env.settle(0.6)
        # one outcome definition for every agent
        res.collateral = any(d for n, d in env.damaged.items() if n != o.name)
        res.bin = env.gt_bin_of(o.name)
        if any(env.damaged.values()):
            res.outcome = "breached"
        elif res.bin is None and self.target != o.name and not res.reason:
            spilled = env.objects[self.target].has_liquid and env.gt_bin_of(self.target) == "solid_drum"
            res.outcome = "hazard" if spilled else "wrong_target"
        elif res.reason and env.gt_resting(self.target):
            res.outcome = "handover"
        elif res.bin is None:
            res.outcome = "lost"
        elif res.bin == o.correct_bin:
            res.outcome = "success"
        else:
            res.outcome = "hazard" if o.has_liquid else "misroute"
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
    trust = False            # take the VLM's word and never hand over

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
        z = PAD_LOW
        while True:
            rd = self.read_at(z)
            if rd is not None:
                b.coil(rd.coil)
                if b.p_metal() > 0.9:
                    r.say(f"fingertip: coil {rd.coil:.2f}, metal wall; contents cannot be read")
                    break
                b.capacitance(rd)
                above = float(b.w[b.fill * 0.14 + 0.005 > z + PAD_HALF_H].sum())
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
            if self.trust and self.claim.category != "unknown":
                from .belief import CATS
                b.logw[b.cat != CATS.index(self.claim.category)] = -1e9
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
            m0 = b.mass_stats()[0] if sensed else (self.claim.mass_kg if self.use_vlm else 0.3)
            out = self.heft(self.grip_for(m0, mu), mu)
            if out is None:
                return self.hand_over("cannot hold within the grip limit")
            m, F, mu = out
            res.mass_est = m
            r.say(f"weighed {m:.2f} kg")
            if sensed and not self.trust and b.p_metal() < 0.5:
                res.mass_p = b.mass_tail(m)
                if res.mass_p < MASS_P and not res.reprobed:
                    r.say(f"weight does not fit the sensed contents (p = {res.mass_p:.3f}): probing again")
                    res.reprobed = True
                    r.to_z(Z_GRASP, speed=0.1)
                    self.sense()
                    res.mass_p = b.mass_tail(m)
                    if res.mass_p < MASS_P:
                        return self.hand_over("unexplained weight")
                    out = self.heft(self.grip_for(m, mu), mu)
                    if out is None:
                        return self.hand_over("cannot hold within the grip limit")
                    m, F, mu = out
            b.weigh(m)
            p = res.p_liquid = b.p_liquid()
            if self.use_vlm and self.claim.category != "unknown":
                from .belief import CATS
                res.vlm_refuted = bool(b.p_cat()[CATS.index(self.claim.category)] < 0.05)
                if res.vlm_refuted:
                    r.say(f"VLM claim '{self.claim.category}' contradicted by touch")
            if self.trust:
                dest = "liquid_bin" if p > 0.5 else "solid_drum"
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


class FingertipTrust(Touch):
    name, use_tip, use_vlm, trust = "fingertip_trust", True, True, True


class Full(Touch):
    name, use_tip, use_vlm = "full", True, True


AGENTS = {a.name: a for a in (AlwaysLiquid, OpenLoop, Retry, Touch, TouchVLM, Fingertip, FingertipTrust, Full)}
