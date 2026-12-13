"""Contents-sensing fingertip: through-wall capacitance at three frequencies, plus a coil.

Physical model
--------------
The two fingertips face each other across the container, so each pair of
opposing electrodes forms one capacitor. Its layers are in series: air gap
(a flat pad on a round wall), wall, contents, wall, air gap. With complex
permittivity ``eps* = eps_r - j sigma / (w eps0)`` the complex capacitance is

    C* = eps0 A / (2 g + 2 t / eps_wall + D / eps*_contents)

Two consequences matter. A conductive liquid behaves as a conductor at low
frequency, so the wall and gap alone set the reading, and loss does not simply
grow with conductivity (Maxwell-Wagner relaxation). And a metal wall replaces
the contents entirely: nothing inside can be seen.

Simulation and estimator deliberately differ. The simulated reading also has
an unknown gap, true wall thickness, per-grasp gain loss to ground, crosstalk
between electrodes, stray offset and, sometimes, a liquid film on the outside,
and the contents' electrical properties differ from the handbook values.
The estimator (``belief.py``) uses design and handbook values only. It does share
the layered-capacitor equation and the list of possible contents, so its
accuracy here is a best case.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .scene import BASE_T, CONTENTS, INNER_H, INNER_VOLUME_L, OBJ_R, PAD_HALF_H, WALLS, ObjectSpec

EPS0 = 8.854e-12
FREQS = np.array([1e5, 1e6, 1e7])          # Hz
N_TAXELS = 5
TAXEL_H = 2 * PAD_HALF_H / N_TAXELS        # 8 mm
ELECTRODE_W = 0.020
AREA = TAXEL_H * ELECTRODE_W
GAP_CURVE = (ELECTRODE_W / 2) ** 2 / (6 * OBJ_R)   # mean air gap of a flat pad on a cylinder
NOISE_FF = 2.0


def layered_cstar(eps_r, sigma, t_wall, eps_wall, gap):
    """Complex capacitance in fF, shape (..., n_freq). Real part stores charge, imaginary part is loss."""
    eps_r, sigma, t_wall, eps_wall, gap = [np.asarray(v, float)[..., None] for v in (eps_r, sigma, t_wall, eps_wall, gap)]
    eps_c = eps_r - 1j * sigma / (2 * np.pi * FREQS * EPS0)
    z = 2 * gap + 2 * t_wall / eps_wall + (2 * OBJ_R - 2 * t_wall) / eps_c
    return EPS0 * AREA / z * 1e15


def coverage(fill, pad_z):
    """Fraction of each electrode below the fill level, for a pad centred ``pad_z`` above the bench."""
    lo = pad_z - PAD_HALF_H + TAXEL_H * np.arange(N_TAXELS)
    level = BASE_T + np.asarray(fill)[..., None] * INNER_H
    return np.clip((level - lo) / TAXEL_H, 0, 1)


@dataclass
class TipReading:
    pad_z: float
    cap: np.ndarray       # (N_TAXELS, n_freq) fF
    loss: np.ndarray      # (N_TAXELS, n_freq) fF
    coil: float


class ContentsFingertip:
    """Simulates readings from ground truth, with nuisances the estimator is not told about."""

    def __init__(self, rng: np.random.Generator, nuisance: float = 1.0):
        self.rng, self.k = rng, nuisance
        # this container's contents are not exactly the handbook material
        self.eps_err = 1 + rng.uniform(-0.2, 0.2) * nuisance
        self.sig_err = float(np.exp(rng.normal(0, 0.5 * nuisance)))

    def read(self, obj: ObjectSpec, pad_z: float) -> TipReading:
        rng, k, wall, c = self.rng, self.k, WALLS[obj.wall], CONTENTS[obj.contents]
        # draw every nuisance on every call so all containers use the same amount of randomness
        gap = GAP_CURVE + rng.uniform(0, 0.3e-3) * k
        gain = 1 - k * rng.uniform(-0.05, 0.25)
        offset, xt = rng.normal(0, 4.0 * k), 0.10 * min(k, 2)
        film = rng.uniform(10, 60) if obj.wet_outside else 0.0
        noise = rng.normal(0, NOISE_FF * k, (2, N_TAXELS, len(FREQS)))
        near = rng.uniform(0.2, 1.0)
        coil_noise = rng.normal(0, 0.03 * k)
        if wall["metal"]:
            cs = np.full((N_TAXELS, len(FREQS)), EPS0 * AREA / (2 * gap) * 1e15, complex)
        else:
            w = coverage(obj.fill, pad_z)[:, None]
            full = layered_cstar(max(1.0, c["eps"] * self.eps_err), c["sigma"] * self.sig_err, obj.wall_t, wall["eps"], gap)
            dry = layered_cstar(1.0, 0.0, obj.wall_t, wall["eps"], gap)
            cs = gain * (w * full + (1 - w) * dry)
            pad = np.pad(cs, ((1, 1), (0, 0)), mode="edge")
            cs = (1 - 2 * xt) * cs + xt * (pad[:-2] + pad[2:])
        coil = wall["coil"] + 0.15 * near * min(obj.debris_mass / 0.3, 2) + coil_noise
        if c["sigma"] > 1:
            coil += 0.03 * obj.fill
        return TipReading(pad_z, cs.real + offset + film + noise[0], -cs.imag + noise[1], float(coil))


# ----------------------------------------------------------------- slosh test
# Slosh test: lift, shake sideways, hold still, and read the swaying force at the wrist.
#
# A liquid with a free surface keeps swinging after the shake, at its first sloshing mode; dry contents settle at
# once. For an upright cylinder of radius R holding liquid to depth h (Abramson 1966; Ibrahim 2005), with
# xi = 1.841:
#
#     omega^2 = (g xi / R) tanh(xi h / R)
#     m_slosh = m_liquid * 2 R / (xi (xi^2 - 1) h) * tanh(xi h / R)
#
# The robot reads the mean amplitude of the residual sway over a window T after the shake stops, so damping
# (zeta, which rises with viscosity) lowers the reading by (1 - exp(-zeta omega T)) / (zeta omega T). A thin layer
# is damped more by the base. A metal wall changes nothing, which is why the test helps where the fingertip is
# blind. A container filled almost to the lid has no room to slosh.
#
# As with the fingertip, simulation and estimator differ: the simulated reading also has an unknown true damping,
# the shake strength varies with grip compliance, and the wrist sensor adds noise and a small floor from grip
# micro-slip and settling of dry contents. The estimator uses handbook damping and the nominal shake only. It
# shares the sloshing equations, so its accuracy here is a best case.
XI, SLOSH_ACC, SLOSH_T = 1.841, 3.0, 1.5      # first mode root; nominal shake acceleration (m/s^2); window (s)
SLOSH_HEADROOM = 0.01                          # m of air under the lid needed for a full slosh
SLOSH_NOISE = 0.015                            # N, wrist sensor noise in the sloshing band


def slosh_amp(fill, density, zeta, r_in, acc=SLOSH_ACC):
    """Predicted mean residual sway (N), broadcasting over arrays."""
    fill, density, zeta, r_in = [np.asarray(v, float) for v in (fill, density, zeta, r_in)]
    h = np.maximum(fill * INNER_H, 1e-4)
    m_liq = density * INNER_VOLUME_L * fill
    th = np.tanh(XI * h / r_in)
    m1 = m_liq * 2 * r_in / (XI * (XI ** 2 - 1) * h) * th
    omega = np.sqrt(9.81 * XI / r_in * th)
    z = zeta * (1 + 0.01 / h)                                   # thin layers are damped by the base
    zt = np.maximum(z * omega * SLOSH_T, 1e-9)
    decay = np.where(zeta > 0, (1 - np.exp(-zt)) / zt, 0.0)     # dry contents (zeta 0) do not slosh
    room = np.clip((1 - fill) * INNER_H / SLOSH_HEADROOM, 0, 1)
    return m1 * acc * decay * room


class SloshSensor:
    """Simulates the wrist reading from ground truth, with nuisances the estimator is not told about."""

    def __init__(self, rng: np.random.Generator, nuisance: float = 1.0):
        self.rng, self.k = rng, nuisance
        self.zeta_err = float(np.exp(rng.normal(0, 0.5 * nuisance)))    # true damping differs from the handbook

    def read(self, obj: ObjectSpec) -> float:
        rng, k, c = self.rng, self.k, CONTENTS[obj.contents]
        acc = SLOSH_ACC * (1 + rng.uniform(-0.2, 0.2) * k)             # grip compliance changes the shake
        floor = rng.uniform(0, 0.02) * k * (1.5 if obj.contents == "powder" else 1.0)
        noise = rng.normal(0, SLOSH_NOISE * k)
        amp = float(slosh_amp(obj.fill, c["density"], c["zeta"] * self.zeta_err, OBJ_R - obj.wall_t, acc))
        return max(amp + floor + noise, 0.0)
