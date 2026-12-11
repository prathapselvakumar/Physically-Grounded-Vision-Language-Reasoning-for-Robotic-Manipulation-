"""Simulation environment: stepping, sensing, perception and ground-truth checks.

Everything an agent may use goes through :class:`GloveboxEnv` methods that
add realistic noise (``perceive``, ``read_sensors``). Ground-truth helpers
(``gt_*``) are used only for evaluation and logging.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import mujoco
import numpy as np

from .scene import (BINS, DRUM_INNER_HALF, FINGER_CLOSED_Y, MAX_GRIP_FORCE, OBJ_HZ, PAD_HALF_T,
                    SceneSpec, build_mjcf)

G = 9.81


@dataclass
class SensorReading:
    t: float
    hand: np.ndarray          # commanded-frame carriage position (proprioception)
    touch_l: float            # N, tactile normal force left pad
    touch_r: float            # N, tactile normal force right pad
    load: float               # N, wrist load (z actuator force, payload weight + dynamics)
    finger_gap: float         # m, distance between pad inner faces
    slip: float               # m, vertical displacement of object relative to pads
                              #    since grasp (tactile marker-tracking proxy)


class GloveboxEnv:
    def __init__(self, scene: SceneSpec, rng: np.random.Generator,
                 perception_sigma: float = 0.010, perception_outlier_p: float = 0.12,
                 sensor_noise: float = 0.3, record_every: int = 0,
                 render_size=(480, 640), camera: str = "front"):
        self.scene = scene
        # one generator per noise source, so using one sensor never changes another's noise
        (self.rng_touch, self.rng_load, self.rng_slip, self.rng_cam) = [
            np.random.default_rng(s) for s in rng.integers(0, 2 ** 32, size=4)]
        self.slip_gain = float(self.rng_slip.uniform(0.8, 1.2))   # uncalibrated slip sensor
        self.model = mujoco.MjModel.from_xml_string(build_mjcf(scene))
        self.data = mujoco.MjData(self.model)
        self.perception_sigma = perception_sigma
        self.perception_outlier_p = perception_outlier_p
        self.sensor_noise = sensor_noise
        self.objects = {o.name: o for o in scene.objects}

        m = self.model
        self._jid = {n: m.joint(n).id for n in ("hx", "hy", "hz", "fl", "fr")}
        self._qadr = {n: m.jnt_qposadr[j] for n, j in self._jid.items()}
        self._act = {n: m.actuator(n).id for n in ("ax", "ay", "az", "grip_l", "grip_r")}
        self._carriage = m.body("carriage").id
        self._pad_l = m.geom("pad_l").id
        self._pad_r = m.geom("pad_r").id
        self._obj_body = {n: m.body(n).id for n in self.objects}
        self._obj_geom = {n: m.geom(f"{n}_geom").id for n in self.objects}
        self._hand_mass = float(sum(m.body_mass[m.body(b).id] for b in ("carriage", "finger_l", "finger_r")))
        mujoco.mj_forward(m, self.data)
        self.hand_start = self.data.xpos[self._carriage].copy()

        # commanded state
        self.hand_target = self.hand_start.copy()
        self.grip_cmd = 0.0          # >0 closing force, <0 means "open"
        self.open_gripper()

        # bookkeeping
        self.slip_ref: Optional[float] = None
        self.slip_obj: Optional[str] = None
        self.max_pad_force: Dict[str, float] = {n: 0.0 for n in self.objects}
        self.damaged: Dict[str, bool] = {n: False for n in self.objects}
        self._over_crush_steps: Dict[str, int] = {n: 0 for n in self.objects}
        self.log: List[dict] = []
        self.events: List[tuple] = []
        self.phase = "init"

        # rendering
        self.record_every = record_every
        self.frames: List[np.ndarray] = []
        self._renderer = None
        if record_every:
            self._renderer = mujoco.Renderer(m, *render_size)
            self._camera = camera
        self._step_count = 0
        self.settle(0.3)

    # ------------------------------------------------------------- actuation
    def set_hand_target(self, p):
        self.hand_target = np.asarray(p, dtype=float).copy()
        d = self.hand_target - self.hand_start
        self.data.ctrl[self._act["ax"]] = d[0]
        self.data.ctrl[self._act["ay"]] = d[1]
        self.data.ctrl[self._act["az"]] = d[2]

    def set_grip_force(self, f: float):
        """Close the fingers with force ``f`` (N per finger)."""
        f = float(np.clip(f, 0.0, MAX_GRIP_FORCE))
        self.grip_cmd = f
        self.data.ctrl[self._act["grip_l"]] = -f
        self.data.ctrl[self._act["grip_r"]] = -f

    def open_gripper(self):
        self.grip_cmd = -1.0
        self.data.ctrl[self._act["grip_l"]] = 6.0
        self.data.ctrl[self._act["grip_r"]] = 6.0
        self.slip_ref = None
        self.slip_obj = None

    # --------------------------------------------------------------- stepping
    def step(self, n: int = 1, monitor: Optional[Callable[["SensorReading"], bool]] = None) -> bool:
        """Advance ``n`` physics steps. ``monitor`` may return True to abort early.

        Returns True if aborted by the monitor.
        """
        for _ in range(n):
            mujoco.mj_step(self.model, self.data)
            self._step_count += 1
            self._update_damage()
            if self._step_count % 10 == 0:
                r = self.read_sensors()
                self.log.append(dict(t=r.t, phase=self.phase, touch_l=r.touch_l, touch_r=r.touch_r,
                                     load=r.load, slip=r.slip, grip_cmd=max(self.grip_cmd, 0.0),
                                     hand_z=float(r.hand[2]), gap=r.finger_gap))
                if monitor is not None and monitor(r):
                    self._maybe_record()
                    return True
            self._maybe_record()
        return False

    def settle(self, seconds: float):
        self.step(int(seconds / self.model.opt.timestep))

    def _maybe_record(self):
        if self.record_every and self._step_count % self.record_every == 0:
            self._renderer.update_scene(self.data, camera=self._camera)
            self.frames.append(self._renderer.render().copy())

    def _update_damage(self):
        """A container is breached if one pad presses on it above its crush limit for > 40 ms."""
        forces = self._pad_forces()
        for n, gid in self._obj_geom.items():
            f = forces.get(gid, 0.0)
            if f > self.max_pad_force[n]:
                self.max_pad_force[n] = f
            if f > self.objects[n].crush_limit:
                self._over_crush_steps[n] += 1
                if self._over_crush_steps[n] > 20 and not self.damaged[n]:
                    self.damaged[n] = True
                    self.note("DAMAGE", f"{n} breached: pad force {f:.1f} N > limit")
            else:
                self._over_crush_steps[n] = 0

    def _pad_forces(self) -> Dict[int, float]:
        """Max over the two pads of the total normal force each pad applies to each geom."""
        per = {}
        f6 = np.zeros(6)
        pads = (self._pad_l, self._pad_r)
        for i in range(self.data.ncon):
            c = self.data.contact[i]
            if c.geom1 in pads:
                pad, other = c.geom1, c.geom2
            elif c.geom2 in pads:
                pad, other = c.geom2, c.geom1
            else:
                continue
            mujoco.mj_contactForce(self.model, self.data, i, f6)
            per[(pad, other)] = per.get((pad, other), 0.0) + abs(f6[0])
        out: Dict[int, float] = {}
        for (pad, other), f in per.items():
            out[other] = max(out.get(other, 0.0), f)
        return out

    # ---------------------------------------------------------------- sensing
    def read_sensors(self) -> SensorReading:
        d, n = self.data, self.sensor_noise
        touch_l = max(0.0, d.sensordata[0] + self.rng_touch.normal(0, n))
        touch_r = max(0.0, d.sensordata[1] + self.rng_touch.normal(0, n))
        # wrist F/T model: force between carriage and fingers/payload, i.e. actuator force
        # minus the axis damping and the carriage's own inertia (both known to the controller)
        jz = self._jid["hz"]
        dof = self.model.jnt_dofadr[jz]
        load = (d.actuator_force[self._act["az"]] - self.model.dof_damping[dof] * d.qvel[dof]
                - self._hand_mass * d.qacc[dof] + self.rng_load.normal(0, n))
        hand = d.xpos[self._carriage].copy()
        gap = (FINGER_CLOSED_Y - PAD_HALF_T) * 2 + d.qpos[self._qadr["fl"]] + d.qpos[self._qadr["fr"]]
        slip = 0.0
        if self.slip_ref is not None and self.slip_obj is not None:
            rel = d.xpos[self._obj_body[self.slip_obj]][2] - hand[2]
            slip = float(self.slip_gain * (self.slip_ref - rel) + self.rng_slip.normal(0, 0.0004))
        return SensorReading(t=float(d.time), hand=hand, touch_l=float(touch_l), touch_r=float(touch_r),
                             load=float(load), finger_gap=float(gap), slip=slip)

    def arm_slip_sensor(self, obj: str):
        """Zero the tactile slip estimate at the current grasp (marker reference frame)."""
        hand = self.data.xpos[self._carriage]
        self.slip_ref = float(self.data.xpos[self._obj_body[obj]][2] - hand[2])
        self.slip_obj = obj

    def perceive(self, obj: str, sigma_scale: float = 1.0) -> np.ndarray:
        """Noisy camera estimate of an object's (x, y, z) centre.

        With probability ``perception_outlier_p`` the estimate is an outlier
        (glare off the glovebox panel, partial occlusion by gloves, ...).
        """
        p = self.data.xpos[self._obj_body[obj]].copy()
        s = self.perception_sigma * sigma_scale
        if self.rng_cam.random() < self.perception_outlier_p * sigma_scale:
            s = 0.045 * sigma_scale
        p[:2] += self.rng_cam.normal(0, s, size=2)
        return p

    def see_in_bin(self, obj: str, bin_name: str) -> bool:
        """Camera check that an object is in a bin; wrong in 2% of looks."""
        return self.gt_in_bin(obj, bin_name) != (self.rng_cam.random() < 0.02)

    # ------------------------------------------------------- ground truth only
    def gt_obj_pos(self, obj: str) -> np.ndarray:
        return self.data.xpos[self._obj_body[obj]].copy()

    def gt_bin_of(self, obj: str):
        """Name of the bin the object rests in, or None."""
        for b in BINS:
            if self.gt_in_bin(obj, b):
                return b
        return None

    def gt_in_bin(self, obj: str, bin_name: str) -> bool:
        p = self.gt_obj_pos(obj)
        cx, cy = BINS[bin_name]["center"]
        return (abs(p[0] - cx) < DRUM_INNER_HALF and abs(p[1] - cy) < DRUM_INNER_HALF
                and p[2] < 0.2)

    def gt_upright(self, obj: str) -> bool:
        R = self.data.xmat[self._obj_body[obj]].reshape(3, 3)
        return R[2, 2] > 0.9

    def note(self, kind: str, msg: str = ""):
        self.events.append((round(float(self.data.time), 3), kind, msg))

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

    def gt_resting(self, obj: str) -> bool:
        """Upright on the bench, where an operator can take over."""
        return self.gt_upright(obj) and self.gt_obj_pos(obj)[2] < OBJ_HZ + 0.02
