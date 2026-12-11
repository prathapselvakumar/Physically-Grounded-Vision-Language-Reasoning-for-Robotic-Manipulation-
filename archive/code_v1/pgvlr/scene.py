"""MuJoCo scene construction for a glovebox-style pick-and-place cell.

The cell contains
  * a Cartesian gripper (x/y/z position-controlled carriage, gravity
    compensated so the z-actuator force acts as a wrist load cell) with two
    force-controlled fingers. Each finger pad carries a tactile normal-force
    sensor and, in software (see ``sensing.py``), an *electro-tactile* array:
    capacitive electrodes stacked along the pad height and an inductive coil;
  * closed containers whose appearance is fixed by their category but whose
    contents (liquid type, fill level) and hence mass, plus friction and crush
    limit, are hidden and randomised per episode;
  * an open-topped waste drum, the usual placement target.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

# ---------------------------------------------------------------- geometry
OBJ_HALF = (0.04, 0.04, 0.075)           # container half-sizes: 8 x 8 x 15 cm
INNER_VOLUME_L = 0.70                    # usable internal volume (litres)
# two destinations: a yellow solid-waste drum and a blue liquid-waste bin
BINS = {
    "solid_drum": dict(center=(0.38, 0.24), rgba="0.95 0.75 0.1 1", label="yellow solid-waste drum"),
    "liquid_bin": dict(center=(0.38, -0.10), rgba="0.2 0.45 0.85 1", label="blue liquid-waste bin"),
}
DRUM_INNER_HALF = 0.11
DRUM_WALL_H = 0.12
PAD_HALF_H = 0.06                        # pad half-height: 12 cm tall pads
FINGER_Z_OFFSET = -0.075                 # pad centre below the palm
PALM_GRASP_Z = OBJ_HALF[2] - FINGER_Z_OFFSET   # palm height that centres pads on the container
FINGER_CLOSED_Y = 0.012                  # finger body y at q = 0
PAD_HALF_T = 0.005                       # pad half-thickness
MAX_GRIP_FORCE = 80.0                    # N per finger


# ----------------------------------------------------------------- contents
# density (kg/L), relative permittivity, conductivity (S/m), render colour
LIQUIDS = {
    "empty":   dict(density=0.00, eps_r=1.0,  sigma=0.0,   rgba=(1, 1, 1, 0)),
    "oil":     dict(density=0.88, eps_r=2.2,  sigma=0.0,   rgba=(0.85, 0.65, 0.15, 0.9)),
    "solvent": dict(density=0.79, eps_r=21.0, sigma=1e-4,  rgba=(0.7, 0.85, 0.95, 0.8)),
    "water":   dict(density=1.00, eps_r=80.0, sigma=0.01,  rgba=(0.25, 0.5, 0.9, 0.8)),
    "sludge":  dict(density=1.60, eps_r=60.0, sigma=2.0,   rgba=(0.35, 0.3, 0.22, 0.95)),
}

# Wall material drives how the electro-tactile fingertip sees through it.
#   cap_coupling: fraction of the capacitive field that penetrates the wall
#                 (a grounded metal wall is a Faraday shield -> ~0)
#   ind_response: eddy-current response of the wall itself (inductive coil)
WALLS = {
    "plastic": dict(cap_coupling=1.0, ind_response=0.0),
    "glass":   dict(cap_coupling=0.85, ind_response=0.0),
    "steel":   dict(cap_coupling=0.02, ind_response=1.0),
    "lead":    dict(cap_coupling=0.01, ind_response=0.6),   # lower sigma than steel, thicker
}


@dataclass
class ObjectSpec:
    """Ground truth for one container. Everything except appearance is hidden."""
    name: str
    category: str
    color_name: str
    rgba: Tuple[float, float, float, float]
    wall: str
    pos: Tuple[float, float]
    shell_mass: float
    liquid: str
    fill: float               # fraction of internal height filled, 0..1
    friction: float
    crush_limit: float        # N normal force that breaches the container
    debris_mass: float = 0.0  # hidden dense solid inside (e.g. a metal fragment)

    @property
    def mass(self) -> float:
        return (self.shell_mass + self.debris_mass
                + LIQUIDS[self.liquid]["density"] * INNER_VOLUME_L * self.fill)

    @property
    def has_liquid(self) -> bool:
        return self.liquid != "empty" and self.fill > 0.0

    @property
    def correct_bin(self) -> str:
        return "liquid_bin" if self.has_liquid else "solid_drum"


@dataclass
class SceneSpec:
    objects: List[ObjectSpec] = field(default_factory=list)


def _object_xml(o: ObjectSpec) -> str:
    hx, hy, hz = OBJ_HALF
    r, g, b, a = o.rgba
    # visual-only liquid column so renders show what the fingertips are sensing
    liq = LIQUIDS[o.liquid]
    lvl = max(o.fill, 1e-3) * (2 * hz - 0.01)
    lr, lg, lb, la = liq["rgba"]
    liquid_geom = ""
    if o.liquid != "empty" and o.fill > 0.01 and o.wall in ("plastic", "glass"):
        liquid_geom = (f'<geom type="box" size="{hx - 0.004} {hy - 0.004} {lvl / 2:.4f}" '
                       f'pos="0 0 {-hz + 0.005 + lvl / 2:.4f}" rgba="{lr} {lg} {lb} {la}" '
                       f'contype="0" conaffinity="0" mass="0.0001"/>')
    return f"""
    <body name="{o.name}" pos="{o.pos[0]:.4f} {o.pos[1]:.4f} {hz + 0.0005:.4f}">
      <freejoint name="{o.name}_free"/>
      <geom name="{o.name}_geom" type="box" size="{hx} {hy} {hz}" mass="{o.mass:.4f}"
            friction="{o.friction:.3f} 0.005 0.0001" rgba="{r} {g} {b} {a}" condim="4"/>
      {liquid_geom}
      <geom type="cylinder" size="0.022 0.006" pos="0 0 {hz:.3f}" rgba="0.15 0.15 0.15 1"
            contype="0" conaffinity="0" mass="0.0001"/>
    </body>"""


def _bin_xml(name: str, cx: float, cy: float, rgba: str) -> str:
    h, w, t = DRUM_WALL_H / 2, DRUM_INNER_HALF, 0.006
    walls = []
    for i, (dx, dy, sx, sy) in enumerate([
        (w + t, 0, t, w + 2 * t), (-(w + t), 0, t, w + 2 * t),
        (0, w + t, w + 2 * t, t), (0, -(w + t), w + 2 * t, t),
    ]):
        walls.append(f'<geom name="{name}_wall{i}" type="box" pos="{dx} {dy} {h}" size="{sx} {sy} {h}" '
                     f'rgba="{rgba}" friction="0.3 0.005 0.0001"/>')
    walls.append(f'<geom name="{name}_floor" type="box" pos="0 0 0.003" size="{w} {w} 0.003" rgba="0.3 0.3 0.3 1"/>')
    return f'<body name="{name}" pos="{cx} {cy} 0">{"".join(walls)}</body>'


def build_mjcf(scene: SceneSpec, hand_start=(0.0, -0.05, 0.34)) -> str:
    objs = "".join(_object_xml(o) for o in scene.objects)
    hx, hy, hz = hand_start
    fz, ph, pt, fy = FINGER_Z_OFFSET, PAD_HALF_H, PAD_HALF_T, FINGER_CLOSED_Y
    return f"""
<mujoco model="glovebox_cell">
  <compiler angle="degree"/>
  <option timestep="0.002" cone="elliptic" impratio="10" noslip_iterations="4"/>
  <visual>
    <global offwidth="1280" offheight="960"/>
    <quality shadowsize="4096"/>
    <headlight ambient="0.4 0.4 0.4" diffuse="0.45 0.45 0.45"/>
  </visual>
  <asset>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.86 0.87 0.88" rgb2="0.80 0.81 0.83" width="256" height="256"/>
    <material name="grid" texture="grid" texrepeat="8 8" reflectance="0.05"/>
  </asset>
  <default>
    <geom solref="0.004 1" solimp="0.95 0.99 0.001"/>
  </default>
  <worldbody>
    <light pos="0.2 -0.4 1.4" dir="-0.1 0.3 -1" diffuse="0.6 0.6 0.6" castshadow="true"/>
    <geom name="table" type="plane" size="0.8 0.8 0.02" material="grid" friction="0.1 0.005 0.0001"/>
    <geom type="box" pos="0.15 0.62 0.35" size="0.65 0.01 0.35" rgba="0.6 0.75 0.85 0.2" contype="0" conaffinity="0"/>
    <geom type="cylinder" pos="-0.05 0.61 0.38" euler="90 0 0" size="0.09 0.012" rgba="0.15 0.15 0.15 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" pos="0.35 0.61 0.38" euler="90 0 0" size="0.09 0.012" rgba="0.15 0.15 0.15 1" contype="0" conaffinity="0"/>
    <camera name="front" pos="0.16 -0.95 0.62" xyaxes="1 0 0 0 0.5 0.866"/>
    <camera name="close" pos="0.35 -0.55 0.35" xyaxes="0.85 0.53 0 -0.2 0.32 0.93"/>

    {"".join(_bin_xml(n, *b["center"], b["rgba"]) for n, b in BINS.items())}

    <body name="carriage" pos="{hx} {hy} {hz}" gravcomp="1">
      <joint name="hx" type="slide" axis="1 0 0" damping="250" range="-0.5 0.7"/>
      <joint name="hy" type="slide" axis="0 1 0" damping="250" range="-0.6 0.6"/>
      <joint name="hz" type="slide" axis="0 0 1" damping="300" range="-0.3 0.3"/>
      <geom type="box" pos="0 0 0.012" size="0.03 0.06 0.012" rgba="0.25 0.27 0.3 1" mass="0.8" contype="0" conaffinity="0"/>
      <geom type="cylinder" pos="0 0 0.14" size="0.014 0.12" rgba="0.4 0.42 0.45 1" mass="0.1" contype="0" conaffinity="0"/>
      <body name="finger_l" pos="0 {fy} {fz}" gravcomp="1">
        <joint name="fl" type="slide" axis="0 1 0" range="0 0.05" damping="60"/>
        <geom name="pad_l" type="box" size="0.018 {pt} {ph}" rgba="0.85 0.35 0.2 1" mass="0.05"
              friction="0.1 0.005 0.0001" condim="4"/>
        <geom type="box" pos="0 0.008 {ph - 0.005}" size="0.014 0.004 0.012" rgba="0.3 0.3 0.33 1" mass="0.01" contype="0" conaffinity="0"/>
        <site name="tactile_l" pos="0 -0.004 0" size="0.019 0.003 {ph + 0.001}" type="box" rgba="0 0 0 0"/>
      </body>
      <body name="finger_r" pos="0 -{fy} {fz}" gravcomp="1">
        <joint name="fr" type="slide" axis="0 -1 0" range="0 0.05" damping="60"/>
        <geom name="pad_r" type="box" size="0.018 {pt} {ph}" rgba="0.85 0.35 0.2 1" mass="0.05"
              friction="0.1 0.005 0.0001" condim="4"/>
        <geom type="box" pos="0 -0.008 {ph - 0.005}" size="0.014 0.004 0.012" rgba="0.3 0.3 0.33 1" mass="0.01" contype="0" conaffinity="0"/>
        <site name="tactile_r" pos="0 0.004 0" size="0.019 0.003 {ph + 0.001}" type="box" rgba="0 0 0 0"/>
      </body>
    </body>
    {objs}
  </worldbody>
  <actuator>
    <position name="ax" joint="hx" kp="4000" forcerange="-150 150"/>
    <position name="ay" joint="hy" kp="4000" forcerange="-150 150"/>
    <position name="az" joint="hz" kp="6000" forcerange="-250 250"/>
    <motor name="grip_l" joint="fl" ctrlrange="-{MAX_GRIP_FORCE} 10"/>
    <motor name="grip_r" joint="fr" ctrlrange="-{MAX_GRIP_FORCE} 10"/>
  </actuator>
  <sensor>
    <touch name="touch_l" site="tactile_l"/>
    <touch name="touch_r" site="tactile_r"/>
  </sensor>
</mujoco>"""


# --------------------------------------------------------------- categories
# Appearance is fixed per category; contents and physics are hidden. Sealed
# canisters are the hard case: identical outside, anything inside, and the
# metal wall blinds capacitive sensing.
CATEGORIES = {
    "sample_bottle": dict(
        label="plastic sample bottle", color_name="white", rgba=(0.93, 0.93, 0.93, 0.35), wall="plastic",
        shell=(0.06, 0.10), friction=(0.35, 0.60), crush=(28.0, 36.0)),
    "glass_jar": dict(
        label="thin-walled glass jar", color_name="clear", rgba=(0.75, 0.88, 0.95, 0.3), wall="glass",
        shell=(0.25, 0.32), friction=(0.30, 0.45), crush=(20.0, 28.0)),
    "sealed_canister": dict(
        label="sealed steel canister", color_name="grey", rgba=(0.55, 0.57, 0.6, 1), wall="steel",
        shell=(0.35, 0.45), friction=(0.25, 0.40), crush=(70.0, 90.0)),
    "shielded_pot": dict(
        label="lead-shielded pot", color_name="green", rgba=(0.3, 0.52, 0.35, 1), wall="lead",
        shell=(1.40, 1.80), friction=(0.30, 0.45), crush=(90.0, 120.0)),
}
LIQUID_NAMES = list(LIQUIDS)


def sample_object(rng: np.random.Generator, name: str, category: str, pos) -> ObjectSpec:
    spec = CATEGORIES[category]
    liquid = str(rng.choice(LIQUID_NAMES))
    fill = 0.0 if liquid == "empty" else float(rng.uniform(0.15, 0.95))
    # 10% of containers hide a dense fragment that no sensor sees directly
    debris = float(rng.uniform(0.3, 0.6)) if rng.random() < 0.10 else 0.0
    return ObjectSpec(
        name=name, category=category, color_name=spec["color_name"], rgba=spec["rgba"], wall=spec["wall"],
        pos=pos, shell_mass=float(rng.uniform(*spec["shell"])), liquid=liquid, fill=fill,
        friction=float(rng.uniform(*spec["friction"])), crush_limit=float(rng.uniform(*spec["crush"])),
        debris_mass=debris)


def sample_scene(rng: np.random.Generator, target_category: str, n_distractors: int = 2) -> Tuple[SceneSpec, str]:
    """One target container plus distractors of other categories. Returns (scene, target name)."""
    cats = [target_category] + list(rng.choice([c for c in CATEGORIES if c != target_category],
                                               size=n_distractors, replace=False))
    slots = [(x, y) for x in (-0.12, 0.02, 0.16) for y in (-0.30, -0.16)]
    idx = rng.choice(len(slots), size=len(cats), replace=False)
    objs = []
    for i, (c, k) in enumerate(zip(cats, idx)):
        x, y = slots[k]
        pos = (x + rng.uniform(-0.01, 0.01), y + rng.uniform(-0.01, 0.01))
        objs.append(sample_object(rng, f"obj{i}", c, pos))
    return SceneSpec(objs), "obj0"
