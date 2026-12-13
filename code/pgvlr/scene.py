"""MuJoCo scene construction for a glovebox-style pick-and-place cell.

The cell contains a Cartesian gripper with two short (4 cm) force-controlled
fingertips, cylindrical closed containers with hidden contents, and two waste
bins. A container's appearance is fixed by its category. Its contents, fill,
tare, wall thickness, friction and crush limit are hidden and randomised.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

# ---------------------------------------------------------------- geometry
OBJ_R, OBJ_HZ = 0.04, 0.075              # cylinder: 8 cm diameter, 15 cm tall
BASE_T = 0.005                           # base and lid thickness
INNER_H = 2 * OBJ_HZ - 2 * BASE_T        # internal height
INNER_VOLUME_L = 0.60                    # usable internal volume (litres)
BINS = {
    "solid_drum": dict(center=(0.38, 0.24), rgba="0.95 0.75 0.1 1", label="yellow solid-waste drum"),
    "liquid_bin": dict(center=(0.38, -0.10), rgba="0.2 0.45 0.85 1", label="blue liquid-waste bin"),
}
DRUM_INNER_HALF = 0.11
DRUM_WALL_H = 0.12
PAD_HALF_H = 0.02                        # fingertip half-height: 4 cm tall
FINGER_Z_OFFSET = -0.125                 # fingertip centre below the palm
FINGER_CLOSED_Y = 0.012
PAD_HALF_T = 0.005
MAX_GRIP_FORCE = 80.0                    # N per finger

# ----------------------------------------------------------------- contents
# density (kg/L of fill), relative permittivity, conductivity (S/m), colour, and sloshing damping ratio
# (zeta: liquids only; handbook-style guesses that rise with viscosity, used by the slosh test)
CONTENTS = {
    "empty":   dict(liquid=False, density=0.00, eps=1.0,  sigma=0.0,  zeta=0.000, rgba=(1, 1, 1, 0)),
    "wipes":   dict(liquid=False, density=0.15, eps=1.4,  sigma=0.0,  zeta=0.000, rgba=(0.93, 0.93, 0.88, 1)),
    "powder":  dict(liquid=False, density=1.10, eps=2.6,  sigma=0.0,  zeta=0.000, rgba=(0.76, 0.66, 0.5, 1)),
    "oil":     dict(liquid=True,  density=0.88, eps=2.2,  sigma=0.0,  zeta=0.030, rgba=(0.85, 0.65, 0.15, 0.9)),
    "solvent": dict(liquid=True,  density=0.79, eps=24.0, sigma=1e-4, zeta=0.004, rgba=(0.7, 0.85, 0.95, 0.8)),
    "water":   dict(liquid=True,  density=1.00, eps=78.0, sigma=0.01, zeta=0.005, rgba=(0.25, 0.5, 0.9, 0.8)),
    "sludge":  dict(liquid=True,  density=1.30, eps=60.0, sigma=2.0,  zeta=0.150, rgba=(0.35, 0.3, 0.22, 0.95)),
}
LIQUID_NAMES = [n for n, c in CONTENTS.items() if c["liquid"]]
DRY_NAMES = [n for n, c in CONTENTS.items() if not c["liquid"]]

# wall: nominal thickness (m) and permittivity; metal shields the electric field
WALLS = {
    "plastic": dict(metal=False, t=0.0015, eps=2.3, coil=0.0),
    "glass":   dict(metal=False, t=0.0030, eps=6.0, coil=0.0),
    "steel":   dict(metal=True,  t=0.0010, eps=1.0, coil=0.7),
    "lead":    dict(metal=True,  t=0.0050, eps=1.0, coil=0.9),   # lead conducts better than stainless steel
}

# Site register: what an operator would know about each approved container type
# (tare, tare tolerance and an engineered grip limit). It is not exact: true
# tares deviate, and one container in twenty is cracked or corroded.
CATEGORIES = {
    "sample_bottle": dict(label="opaque plastic bottle", color_name="white", rgba=(0.93, 0.93, 0.93, 1), wall="plastic",
                          tare=0.08, tol=0.012, grip_cap=24.0, friction=(0.35, 0.60), crush=(28.0, 36.0)),
    "glass_jar": dict(label="clear glass jar", color_name="clear", rgba=(0.75, 0.88, 0.95, 0.28), wall="glass",
                      tare=0.28, tol=0.02, grip_cap=17.0, friction=(0.30, 0.45), crush=(20.0, 28.0)),
    "sealed_canister": dict(label="steel canister", color_name="grey", rgba=(0.55, 0.57, 0.6, 1), wall="steel",
                            tare=0.40, tol=0.03, grip_cap=60.0, friction=(0.25, 0.40), crush=(70.0, 90.0)),
    "shielded_pot": dict(label="lead pot", color_name="green", rgba=(0.3, 0.52, 0.35, 1), wall="lead",
                         tare=1.60, tol=0.12, grip_cap=76.0, friction=(0.30, 0.45), crush=(90.0, 120.0)),
}


@dataclass
class ObjectSpec:
    """Ground truth for one container. Everything except appearance is hidden."""
    name: str
    category: str
    pos: Tuple[float, float]
    shell_mass: float
    contents: str
    fill: float                # fraction of internal height, 0..1
    friction: float
    crush_limit: float         # N that breaches the container
    wall_t: float              # true wall thickness (m)
    degraded: bool = False     # cracked or corroded: crush limit halved
    debris_mass: float = 0.0   # hidden metal fragment (kg)
    wet_outside: bool = False  # liquid film on the outer wall

    @property
    def color_name(self):
        return CATEGORIES[self.category]["color_name"]

    @property
    def wall(self):
        return CATEGORIES[self.category]["wall"]

    @property
    def mass(self) -> float:
        return self.shell_mass + self.debris_mass + CONTENTS[self.contents]["density"] * INNER_VOLUME_L * self.fill

    @property
    def has_liquid(self) -> bool:
        return CONTENTS[self.contents]["liquid"]

    @property
    def correct_bin(self) -> str:
        return "liquid_bin" if self.has_liquid else "solid_drum"


@dataclass
class SceneSpec:
    objects: List[ObjectSpec] = field(default_factory=list)


def _object_xml(o: ObjectSpec) -> str:
    r, g, b, a = CATEGORIES[o.category]["rgba"]
    lr, lg, lb, la = CONTENTS[o.contents]["rgba"]
    lvl = max(o.fill, 1e-3) * INNER_H
    column = ""
    if o.contents != "empty" and o.wall == "glass":     # only clear glass shows its contents
        column = (f'<geom type="cylinder" size="{OBJ_R - 0.004} {lvl / 2:.4f}" pos="0 0 {-OBJ_HZ + BASE_T + lvl / 2:.4f}" '
                  f'rgba="{lr} {lg} {lb} {la}" contype="0" conaffinity="0" mass="0.0001"/>')
    return f"""
    <body name="{o.name}" pos="{o.pos[0]:.4f} {o.pos[1]:.4f} {OBJ_HZ + 0.0005:.4f}">
      <freejoint name="{o.name}_free"/>
      <!-- soft pads give a contact patch; rigid cylinder-box contact gives one point, so grip uses a box -->
      <geom name="{o.name}_geom" type="box" size="{OBJ_R} {OBJ_R} {OBJ_HZ}" mass="{o.mass:.4f}"
            friction="{o.friction:.3f} 0.005 0.0001" rgba="0 0 0 0" condim="4"/>
      <geom name="{o.name}_vis" type="cylinder" size="{OBJ_R} {OBJ_HZ}" rgba="{r} {g} {b} {a}"
            contype="0" conaffinity="0" mass="0.0001"/>
      {column}
      <geom type="cylinder" size="0.022 0.006" pos="0 0 {OBJ_HZ:.3f}" rgba="0.15 0.15 0.15 1"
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
        <geom type="box" pos="0 0.004 0.07" size="0.010 0.003 0.055" rgba="0.3 0.3 0.33 1" mass="0.01" contype="0" conaffinity="0"/>
        <site name="tactile_l" pos="0 -0.004 0" size="0.019 0.003 {ph + 0.001}" type="box" rgba="0 0 0 0"/>
      </body>
      <body name="finger_r" pos="0 -{fy} {fz}" gravcomp="1">
        <joint name="fr" type="slide" axis="0 -1 0" range="0 0.05" damping="60"/>
        <geom name="pad_r" type="box" size="0.018 {pt} {ph}" rgba="0.85 0.35 0.2 1" mass="0.05"
              friction="0.1 0.005 0.0001" condim="4"/>
        <geom type="box" pos="0 -0.004 0.07" size="0.010 0.003 0.055" rgba="0.3 0.3 0.33 1" mass="0.01" contype="0" conaffinity="0"/>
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



def sample_object(rng: np.random.Generator, name: str, category: str, pos) -> ObjectSpec:
    cat = CATEGORIES[category]
    liquid = rng.random() < 0.5                       # balanced, so a constant answer scores 50%
    contents = str(rng.choice(LIQUID_NAMES if liquid else DRY_NAMES))
    if contents == "empty":
        fill = 0.0
    elif liquid and rng.random() < 0.25:
        fill = float(rng.uniform(0.01, 0.15))         # residues and puddles
    else:
        fill = float(rng.uniform(0.15, 0.95))
    tare = cat["tare"] + rng.normal(0, cat["tol"])
    if rng.random() < 0.10:                           # variant that the register does not describe well
        tare = cat["tare"] * (1 + rng.choice([-1, 1]) * rng.uniform(0.1, 0.2))
    degraded = bool(rng.random() < 0.05)
    crush = float(rng.uniform(*cat["crush"])) * (0.5 if degraded else 1.0)
    debris = float(rng.uniform(0.02, 0.6)) if rng.random() < 0.10 else 0.0
    return ObjectSpec(name=name, category=category, pos=pos, shell_mass=float(max(tare, 0.5 * cat["tare"])),
                      contents=contents, fill=fill, friction=float(rng.uniform(*cat["friction"])), crush_limit=crush,
                      wall_t=float(WALLS[cat["wall"]]["t"] * rng.uniform(0.7, 1.3)), degraded=degraded,
                      debris_mass=debris, wet_outside=bool(rng.random() < 0.08))


def sample_scene(rng: np.random.Generator, target_category: str, n_distractors: int = 2) -> SceneSpec:
    """One target container (obj0) plus distractors of other categories."""
    cats = [target_category] + list(rng.choice([c for c in CATEGORIES if c != target_category],
                                               size=n_distractors, replace=False))
    slots = [(x, y) for x in (-0.12, 0.02, 0.16) for y in (-0.30, -0.16)]
    idx = rng.choice(len(slots), size=len(cats), replace=False)
    objs = []
    for i, (c, k) in enumerate(zip(cats, idx)):
        x, y = slots[k]
        objs.append(sample_object(rng, f"obj{i}", str(c), (x + rng.uniform(-0.01, 0.01), y + rng.uniform(-0.01, 0.01))))
    return SceneSpec(objs)
