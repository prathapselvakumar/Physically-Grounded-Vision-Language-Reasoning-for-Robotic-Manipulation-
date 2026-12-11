"""Electro-tactile fingertip: capacitive + inductive sensing of container contents.

Physical picture
----------------
Each finger pad carries a column of ``N_TAXELS`` capacitive electrodes
(mutual-capacitance pairs) stacked along its height, plus one planar
inductive coil. With the pads pressed against a container wall:

* **Capacitive taxels** see the dielectric *behind* the wall at their height.
  A taxel level with liquid shows a capacitance shift that grows with the
  liquid's relative permittivity, saturating as eps_r grows,
  ``dC ~ (eps_r - 1) / (eps_r + 2)`` (Clausius-Mossotti form). Driving the
  electrodes with AC and measuring the complex impedance also gives a *loss*
  channel proportional to conductivity: ``D ~ sigma / (sigma + sigma_0)``.
  Stacking taxels vertically turns the column into a level gauge. Water
  (eps_r 80), solvent (21), oil (2.2) and conductive sludge (high loss) are
  therefore separable in (dC, D) space.
* **A grounded metal wall is a Faraday shield**: the capacitive field does
  not penetrate, so steel or lead containers read as "blank". The agent must
  *know* this (it is physics, not pattern matching) and switch modality.
* **The inductive coil** responds to eddy currents in nearby conductors,
  which identifies metal walls (steel vs lead) and hidden metal fragments.

The model is first-order: no fringe-field geometry, no wall-thickness
dependence, no temperature drift. It exists to show *how* such a sensor
enters the reasoning loop, not to predict a particular sensor's output.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from .scene import (CATEGORIES, INNER_VOLUME_L, LIQUIDS, OBJ_HALF, PAD_HALF_H,
                    WALLS, ObjectSpec)

N_TAXELS = 8
CAP_NOISE = 0.025          # normalised units
LOSS_NOISE = 0.02
IND_NOISE = 0.03
SIGMA_0 = 0.05             # S/m, loss-channel half-saturation conductivity


def _g(eps_r: float) -> float:
    return (eps_r - 1.0) / (eps_r + 2.0)


def _h(sigma: float) -> float:
    return sigma / (sigma + SIGMA_0)


def taxel_heights() -> np.ndarray:
    """Taxel centre heights as fractions of the container's internal height."""
    hz = OBJ_HALF[2]
    lo = (hz - PAD_HALF_H) / (2 * hz)
    hi = (hz + PAD_HALF_H) / (2 * hz)
    edges = np.linspace(lo, hi, N_TAXELS + 1)
    return edges


@dataclass
class ElectroReading:
    cap: np.ndarray            # (N_TAXELS,) capacitance shift per taxel, bottom -> top
    loss: np.ndarray           # (N_TAXELS,) dissipation per taxel
    inductive: float           # coil response
    in_contact: bool


class ElectroTactileFingertip:
    """Simulates the readings; consumes ground truth, adds noise."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self.edges = taxel_heights()

    def read(self, obj: ObjectSpec, in_contact: bool, grasp_dz: float = 0.0) -> ElectroReading:
        """``grasp_dz``: vertical offset of the pad centre from the container centre (m)."""
        rng = self.rng
        if not in_contact:
            # electrodes in air: only noise
            return ElectroReading(rng.normal(0, CAP_NOISE, N_TAXELS), rng.normal(0, LOSS_NOISE, N_TAXELS),
                                  float(rng.normal(0, IND_NOISE)), False)
        wall = WALLS[obj.wall]
        liq = LIQUIDS[obj.liquid]
        shift = grasp_dz / (2 * OBJ_HALF[2])
        lo, hi = self.edges[:-1] + shift, self.edges[1:] + shift
        # fraction of each taxel band below the liquid surface
        cover = np.clip((obj.fill - lo) / (hi - lo), 0.0, 1.0) if obj.has_liquid else np.zeros(N_TAXELS)
        k = wall["cap_coupling"]
        cap = k * cover * _g(liq["eps_r"]) + rng.normal(0, CAP_NOISE, N_TAXELS)
        loss = k * cover * _h(liq["sigma"]) + rng.normal(0, LOSS_NOISE, N_TAXELS)
        ind = wall["ind_response"] + 0.08 * (obj.debris_mass > 0) + 0.03 * _h(liq["sigma"]) * obj.fill
        ind += rng.normal(0, IND_NOISE)
        return ElectroReading(cap, loss, float(ind), True)


# --------------------------------------------------------------- estimation
@dataclass
class ContentsEstimate:
    wall: str                     # "non-metal" | "steel" | "lead"
    observable: bool              # False if the wall shields the capacitive field
    liquid: Optional[str]         # best guess, None if unobservable
    fill: Optional[float]
    has_liquid: Optional[bool]
    mass_mean: float              # predicted total mass (kg)
    mass_std: float
    metal_inside: bool            # inductive response from a non-metal container
    scores: Dict[str, float]      # liquid -> distance (lower is better), for explanation


class ContentsEstimator:
    """Turns electro-tactile readings into a belief over contents and mass."""

    cover_threshold = 0.12        # dC above which a taxel counts as wetted

    def __init__(self):
        self.edges = taxel_heights()
        self.signatures = {n: (_g(v["eps_r"]), _h(v["sigma"])) for n, v in LIQUIDS.items() if n != "empty"}

    def estimate(self, r: ElectroReading, category: str) -> ContentsEstimate:
        cat = CATEGORIES[category]
        shell_lo, shell_hi = cat["shell"]
        shell_mu, shell_sd = (shell_lo + shell_hi) / 2, (shell_hi - shell_lo) / np.sqrt(12)
        max_liquid_mass = max(v["density"] for v in LIQUIDS.values()) * INNER_VOLUME_L

        # 1. wall material from the inductive coil
        if r.inductive > 0.8:
            wall = "steel"
        elif r.inductive > 0.35:
            wall = "lead"
        else:
            wall = "non-metal"
        metal_inside = wall == "non-metal" and r.inductive > 0.06

        if wall != "non-metal":
            # Faraday-shielded: contents are electrically invisible. Wide prior.
            mm = shell_mu + 0.5 * max_liquid_mass * 0.95
            ms = np.sqrt(shell_sd ** 2 + (max_liquid_mass * 0.95) ** 2 / 12)
            return ContentsEstimate(wall, False, None, None, None, float(mm), float(ms), False, {})

        # 2. calibrate for the wall's dielectric attenuation (material named by the VLM)
        k = WALLS[cat["wall"]]["cap_coupling"] if WALLS[cat["wall"]]["cap_coupling"] > 0.1 else 1.0
        r = ElectroReading(r.cap / k, r.loss / k, r.inductive, r.in_contact)
        # 3. level gauge: which taxels are wetted
        wet = r.cap > self.cover_threshold
        if not wet.any():
            # nothing above the lowest taxel: empty, or a puddle below the sensing band
            below = self.edges[0]
            mm = shell_mu + 0.5 * below * 0.9 * INNER_VOLUME_L
            ms = np.sqrt(shell_sd ** 2 + (below * 0.9 * INNER_VOLUME_L) ** 2 / 12)
            return ContentsEstimate(wall, True, "empty", 0.0, False, float(mm), float(ms), metal_inside, {})

        # 4. liquid identity from the fully-wetted taxels' (dC, D) signature
        full = r.cap > 0.6 * r.cap.max()
        g_hat = float(np.mean(r.cap[full]))
        h_hat = float(np.mean(r.loss[full]))
        # normalised distance; loss axis weighted more because it separates water/sludge
        scores = {n: float(np.hypot((g_hat - g) / 0.05, (h_hat - h) / 0.08)) for n, (g, h) in self.signatures.items()}
        liquid = min(scores, key=scores.get)

        # 5. fill level from partial coverage of the column
        g_ref = self.signatures[liquid][0]
        cover = np.clip(r.cap / max(g_ref, 1e-3), 0, 1)
        top_wet = int(np.max(np.nonzero(wet)[0]))
        band = self.edges[1] - self.edges[0]
        fill = float(self.edges[top_wet] + cover[top_wet] * band)
        if top_wet == N_TAXELS - 1 and cover[-1] > 0.9:
            fill = float(self.edges[-1])          # at or above the top of the sensing band
        rho = LIQUIDS[liquid]["density"]
        mm = shell_mu + rho * INNER_VOLUME_L * fill
        ms = np.sqrt(shell_sd ** 2 + (rho * INNER_VOLUME_L * band * 0.5) ** 2)
        return ContentsEstimate(wall, True, liquid, fill, True, float(mm), float(ms), metal_inside, scores)
