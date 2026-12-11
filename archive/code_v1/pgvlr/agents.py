"""Agents, from open-loop VLM execution to the full physically grounded loop.

=====================  ==========================================================
Agent                  What it uses
=====================  ==========================================================
``open_loop``          VLM grounding + semantic priors -> fixed plan, no feedback.
``retry``              As open_loop, plus a vision check at the end; replays the
                       plan if the object did not reach a bin (detects failure
                       but does not reason about *why*).
``haptic``             VLM + touch/force: approach-collision check, bilateral
                       grasp check, exploratory *heft* to weigh the object,
                       slip reflex during transport, drop recovery, safe
                       escalation. Sorts by weight.
``grounded``           haptic + electro-tactile fingertip (capacitive level and
                       liquid ID, inductive wall check). Predicts mass before
                       lifting, verifies the prediction with the heft, and
                       sorts by sensed contents.
=====================  ==========================================================
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from .env import G, GloveboxEnv, SensorReading
from .scene import BINS, CATEGORIES, FINGER_Z_OFFSET, OBJ_HALF, PAD_HALF_H, PALM_GRASP_Z
from .sensing import ContentsEstimate, ContentsEstimator, ElectroTactileFingertip
from .vlm import MockVLM, SemanticPrior, TaskSpec, make_instruction

Z_TRAVEL = 0.37          # palm height while carrying (container bottom ~0.22 m, clears bin walls)
Z_RELEASE = 0.32
Z_PREGRASP = 2 * OBJ_HALF[2] + 0.02 - FINGER_Z_OFFSET + PAD_HALF_H   # palm height with pad tips 2 cm above the lids
SAFETY = 1.3             # grip-force safety factor on top of the Coulomb requirement
SLIP_ALARM = 0.002       # m of relative slide that counts as incipient slip
DROP_ALARM = 0.03        # m: object has left the grasp
MAX_ATTEMPTS = 3


@dataclass
class EpisodeResult:
    agent: str
    category: str
    liquid: str
    fill: float
    mass: float
    friction: float
    debris: bool
    success: bool = False
    final_bin: Optional[str] = None
    correct_bin: str = ""
    damaged: bool = False
    drops: int = 0
    escalated: bool = False
    regrasps: int = 0
    slips: int = 0
    sim_time: float = 0.0
    grip_force: float = 0.0
    mass_est: Optional[float] = None
    mass_pred: Optional[float] = None
    liquid_est: Optional[str] = None
    fill_est: Optional[float] = None
    anomaly: bool = False
    log: List[str] = field(default_factory=list)


class Robot:
    """Motion and sensing skills shared by all agents."""

    def __init__(self, env: GloveboxEnv):
        self.env = env

    def say(self, msg: str):
        self.env.note("AGENT", msg)

    def move(self, p, speed: float = 0.3, monitor=None, min_time: float = 0.35) -> bool:
        """Minimum-jerk move of the palm to ``p``. Returns True if the monitor aborted."""
        env = self.env
        p0, p1 = env.hand_target.copy(), np.asarray(p, float)
        T = max(np.linalg.norm(p1 - p0) / speed, min_time)
        n = int(T / env.model.opt.timestep)
        k = 5
        for i in range(0, n, k):
            s = (i + k) / n
            s = min(s, 1.0)
            b = 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5
            env.set_hand_target(p0 + (p1 - p0) * b)
            if env.step(k, monitor):
                self._freeze()
                return True
        if env.step(int(0.15 / env.model.opt.timestep), monitor):
            self._freeze()
            return True
        return False

    def _freeze(self):
        """Stop where the hand actually is, so the position servo stops pushing."""
        self.env.set_hand_target(self.env.read_sensors().hand)

    def grasp_height(self, obj_z: float) -> float:
        return max(obj_z - FINGER_Z_OFFSET, PAD_HALF_H - FINGER_Z_OFFSET + 0.012)

    def close(self, force: float):
        env = self.env
        env.set_grip_force(1.5)
        env.settle(0.35)
        for f in np.linspace(1.5, force, 25):
            env.set_grip_force(f)
            env.step(5)
        env.settle(0.1)

    def bilateral_contact(self, thresh: float = 0.8) -> bool:
        r = self.env.read_sensors()
        return r.touch_l > thresh and r.touch_r > thresh

    def open(self):
        self.env.open_gripper()
        self.env.settle(0.35)


# ======================================================================= base
class Agent:
    name = "base"
    uses_haptics = False
    uses_electro = False
    end_check = False

    def __init__(self, env: GloveboxEnv, vlm: MockVLM, rng: np.random.Generator):
        self.env, self.vlm, self.rng = env, vlm, rng
        self.robot = Robot(env)
        self.fingertip = ElectroTactileFingertip(rng)
        self.estimator = ContentsEstimator()

    # --------------------------------------------------------------- helpers
    def grip_for(self, mass: float, mu: float, cap: float) -> float:
        return float(np.clip(SAFETY * 1.1 * mass * G / (2 * mu), 3.0, cap))

    def pick_bin(self, prior: SemanticPrior, mass_meas: Optional[float], est: Optional[ContentsEstimate],
                 task: TaskSpec, res: EpisodeResult) -> str:
        if est is not None and est.observable:
            liquid = bool(est.has_liquid)
            why = f"capacitive column: {est.liquid}, fill {est.fill:.2f}" if liquid else "capacitive column dry"
        elif mass_meas is not None:
            shell_hi = CATEGORIES[prior.category]["shell"][1]
            liquid = mass_meas > shell_hi + 0.08
            why = f"weight {mass_meas:.2f} kg vs empty <= {shell_hi:.2f} kg"
        else:
            liquid = prior.liquid_guess
            why = f"appearance (VLM confidence {prior.liquid_conf:.2f})"
        b = task.rule["liquid" if liquid else "dry"]
        self.robot.say(f"sort -> {b} ({why})")
        return b

    # --------------------------------------------------------------- episode
    def run(self, max_time: float = 45.0) -> EpisodeResult:
        env = self.env
        target_obj = env.scene.objects[0]
        instr = make_instruction(target_obj)
        task = self.vlm.ground(instr, env.scene.objects)
        obj = env.objects[task.target]
        prior = self.vlm.prior(obj)
        res = EpisodeResult(agent=self.name, category=obj.category, liquid=obj.liquid, fill=obj.fill,
                            mass=obj.mass, friction=obj.friction, debris=obj.debris_mass > 0,
                            correct_bin=obj.correct_bin)
        self.robot.say(f"instruction: {instr}")
        self.robot.say(f"VLM: target={task.target} ({task.target_phrase}); prior mass {prior.mass_kg} kg, "
                       f"mu {prior.friction}, safe force {prior.crush_safe_N} N; {prior.sensing_note}")
        try:
            self.execute(task, obj.name, prior, res, max_time)
        finally:
            env.settle(0.6)
            res.final_bin = env.gt_bin_of(obj.name)
            res.damaged = env.damaged[obj.name]
            res.sim_time = float(env.data.time)
            res.success = (res.final_bin == res.correct_bin) and not res.damaged and not res.escalated
            res.log = [f"{t:6.2f}s {k}: {m}" for t, k, m in env.events]
        return res

    def execute(self, task, obj, prior, res, max_time):
        raise NotImplementedError


# ================================================================ baselines
class OpenLoopAgent(Agent):
    name = "open_loop"

    def execute(self, task, obj, prior, res, max_time):
        r, env = self.robot, self.env
        bin_name = self.pick_bin(prior, None, None, task, res)
        attempts = MAX_ATTEMPTS if self.end_check else 1
        F = self.grip_for(prior.mass_kg, prior.friction, prior.crush_safe_N)
        res.grip_force = F
        for k in range(attempts):
            p = env.perceive(obj)
            gz = r.grasp_height(p[2])
            r.move([p[0], p[1], Z_TRAVEL])
            r.move([p[0], p[1], gz], speed=0.2)
            r.close(F)
            r.move([p[0], p[1], Z_TRAVEL], speed=0.25)
            bx, by = BINS[bin_name]["center"]
            r.move([bx, by, Z_TRAVEL])
            r.move([bx, by, Z_RELEASE], speed=0.15)
            r.open()
            r.move([bx, by, Z_TRAVEL])
            env.settle(0.4)
            if not self.end_check:
                return
            if env.gt_bin_of(obj) is not None:   # vision check: object is in *a* bin
                return
            res.drops += 1
            res.regrasps += 1
            r.say("end check: object not in a bin, replaying plan")
            if env.data.time > max_time:
                return


class RetryAgent(OpenLoopAgent):
    name = "retry"
    end_check = True


# ============================================================ grounded loop
class HapticAgent(Agent):
    name = "haptic"
    uses_haptics = True

    # ------------------------------------------------------------- monitors
    def _approach_monitor(self, r: SensorReading) -> bool:
        # guarded move: any tactile contact before the fingers close means a pad
        # has landed on the object (or a neighbour); stop before loading the lid
        return r.touch_l > 1.5 or r.touch_r > 1.5

    def _acquire(self, obj, F, res, prior) -> bool:
        """Perceive, approach with collision check, close, verify bilateral contact."""
        r, env = self.robot, self.env
        scale = 1.0
        for k in range(MAX_ATTEMPTS + 1):
            p = env.perceive(obj, sigma_scale=scale)
            gz = r.grasp_height(p[2])
            r.open()
            r.move([p[0], p[1], Z_TRAVEL])
            # pads clear the lids above Z_PREGRASP; below it every move is guarded by touch
            r.move([p[0], p[1], Z_PREGRASP], speed=0.25)
            hit = r.move([p[0], p[1], gz], speed=0.08, monitor=self._approach_monitor)
            if hit:
                r.say("approach: pad touched the lid before grasp height -> pose estimate off, re-perceiving closer")
                r.move([p[0], p[1], Z_TRAVEL])
                res.regrasps += 1
                scale = 0.4
                continue
            r.close(min(F, prior.crush_safe_N))
            if r.bilateral_contact():
                return True
            r.say("grasp: no bilateral tactile contact -> re-perceiving")
            res.regrasps += 1
            r.open()
            r.move([p[0], p[1], Z_TRAVEL])
            scale = 0.4
        return False

    def _heft(self, obj, F, mu_hat, prior, res):
        """Lift 3 cm and hold: weigh the object and test the grasp before committing to transport.

        Returns (mass, force, mu_hat) or None if the object cannot be held safely.
        """
        r, env = self.robot, self.env
        cap = prior.crush_safe_N
        for k in range(5):
            env.arm_slip_sensor(obj)
            z0 = env.hand_target[2]
            slipped = r.move(env.hand_target + [0, 0, 0.03], speed=0.04,
                             monitor=lambda s: s.slip > SLIP_ALARM)
            if not slipped:
                loads = []
                env.step(150, monitor=lambda s: loads.append(s.load) or s.slip > SLIP_ALARM)
                slipped = env.read_sensors().slip > SLIP_ALARM
            if not slipped:
                m = float(np.mean(loads)) / G
                r.say(f"heft: holds at {F:.1f} N, measured mass {m:.2f} kg")
                return m, F, mu_hat
            # incipient slip: put it back down gently, squeeze harder
            res.slips += 1
            load_now = max(env.read_sensors().load, 0.0)
            r.move([env.hand_target[0], env.hand_target[1], z0], speed=0.05)
            if load_now > 1.0:   # partial weight was on the fingers: friction upper bound
                mu_hat = min(mu_hat, 0.95 * load_now / (2 * F) + 0.05)
            F_new = min(F * 1.5, cap)
            if F_new <= F + 1e-6:
                r.say(f"heft: slips at the safe force limit {cap:.0f} N -> cannot carry safely, escalating")
                return None
            r.say(f"heft: incipient slip at {F:.1f} N -> regrip at {F_new:.1f} N")
            F = F_new
            r.close(F)
        return None

    def _transport(self, obj, F, cap, bin_name, res) -> str:
        r, env = self.robot, self.env
        state = dict(F=F, last=0.0)
        env.arm_slip_sensor(obj)

        def monitor(s: SensorReading) -> bool:
            if s.slip > DROP_ALARM:
                return True
            if s.slip > state["last"] + SLIP_ALARM and state["F"] < cap:   # slip reflex
                state["F"] = min(state["F"] * 1.3, cap)
                env.set_grip_force(state["F"])
                state["last"] = s.slip
                res.slips += 1
                env.note("REFLEX", f"slip {s.slip * 1000:.1f} mm -> grip {state['F']:.1f} N")
            return False

        bx, by = BINS[bin_name]["center"]
        for target, sp in (([env.hand_target[0], env.hand_target[1], Z_TRAVEL], 0.2),
                           ([bx, by, Z_TRAVEL], 0.3), ([bx, by, Z_RELEASE], 0.15)):
            if r.move(target, speed=sp, monitor=monitor):
                res.drops += 1
                r.say("transport: object left the grasp (tactile + load) -> recovery")
                r.open()
                return "dropped"
        res.grip_force = max(res.grip_force, state["F"])
        r.open()
        r.move([bx, by, Z_TRAVEL])
        return "placed"

    # ---------------------------------------------------------------- sense
    def sense_contents(self, obj, res) -> Optional[ContentsEstimate]:
        return None

    def execute(self, task, obj, prior, res, max_time):
        r, env = self.robot, self.env
        mu_hat = prior.friction
        est = None
        for attempt in range(MAX_ATTEMPTS):
            if env.data.time > max_time:
                break
            F0 = self.grip_for(prior.mass_kg, mu_hat, prior.crush_safe_N)
            if est is not None and est.observable:
                F0 = self.grip_for(est.mass_mean + 2 * est.mass_std, mu_hat, prior.crush_safe_N)
            if not self._acquire(obj, F0, res, prior):
                r.say("could not acquire object -> escalating to operator")
                res.escalated = True
                return
            if self.uses_electro and est is None:
                est = self.sense_contents(obj, res)
                if est is not None and est.observable:
                    F0 = self.grip_for(est.mass_mean + 2 * est.mass_std, mu_hat, prior.crush_safe_N)
                    r.say(f"electro-tactile: grip set to {F0:.1f} N for predicted mass "
                          f"{est.mass_mean:.2f}+/-{est.mass_std:.2f} kg")
                    r.close(F0)
            F0 = self.env.grip_cmd
            out = self._heft(obj, F0, mu_hat, prior, res)
            if out is None:
                res.escalated = True
                r.open()
                r.move(env.hand_target + [0, 0, 0.1])
                return
            m, F, mu_hat = out
            res.mass_est = m
            if est is not None and est.observable:
                z = abs(m - est.mass_mean) / (est.mass_std + 0.05)
                if z > 3:
                    res.anomaly = True
                    r.say(f"VERIFY: weight {m:.2f} kg contradicts electro-tactile prediction "
                          f"{est.mass_mean:.2f} kg (z={z:.1f}) -> hidden content; using measured weight")
                else:
                    r.say(f"verify: weight agrees with electro-tactile prediction (z={z:.1f})")
            F = max(F, self.grip_for(m, mu_hat, prior.crush_safe_N))
            env.set_grip_force(F)
            res.grip_force = F
            bin_name = self.pick_bin(prior, m, est, task, res)
            status = self._transport(obj, F, prior.crush_safe_N, bin_name, res)
            if status == "placed":
                env.settle(0.4)
                if env.gt_bin_of(obj) == bin_name:     # vision confirms placement
                    r.say("verify: object observed inside the target bin")
                    return
                r.say("verify: object not seen in bin -> retry")
            mu_hat *= 0.8
            res.regrasps += 1
        res.escalated = env.gt_bin_of(obj) is None
        if res.escalated:
            r.say("retry budget exhausted -> escalating to operator")


class GroundedAgent(HapticAgent):
    name = "grounded"
    uses_electro = True

    def sense_contents(self, obj, res) -> Optional[ContentsEstimate]:
        env, r = self.env, self.robot
        spec = env.objects[obj]
        in_contact = r.bilateral_contact()
        dz = (env.hand_target[2] + FINGER_Z_OFFSET) - env.gt_obj_pos(obj)[2]
        reading = self.fingertip.read(spec, in_contact, grasp_dz=dz)
        est = self.estimator.estimate(reading, spec.category)
        res.mass_pred = est.mass_mean
        res.liquid_est = est.liquid
        res.fill_est = est.fill
        self.last_reading = reading
        if not est.observable:
            r.say(f"electro-tactile: inductive {reading.inductive:.2f} -> {est.wall} wall; capacitive field "
                  f"shielded, contents unobservable; will weigh by heft")
        elif est.has_liquid:
            r.say(f"electro-tactile: {est.liquid} (eps/loss signature), fill {est.fill:.2f}, "
                  f"predicted mass {est.mass_mean:.2f} kg")
        else:
            r.say("electro-tactile: capacitive column dry -> empty or solid contents")
        if est.metal_inside:
            r.say(f"electro-tactile: inductive {reading.inductive:.2f} on a non-metal wall -> metal inside")
        return est


AGENTS = {a.name: a for a in (OpenLoopAgent, RetryAgent, HapticAgent, GroundedAgent)}
