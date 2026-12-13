"""Probabilistic belief about a container, updated by each claim or measurement.

A set of weighted hypotheses (container type, contents, fill, mass, hidden
fragment) is reweighted by whichever evidence an agent has: the VLM's claims,
the weight, and the fingertip. Because every source passes through the same
belief, each can be added or removed to measure what it contributes, and a
source that contradicts the others can be detected.
"""
from __future__ import annotations

from math import erf

import numpy as np

from .scene import CATEGORIES, CONTENTS, INNER_VOLUME_L, WALLS
from .scene import OBJ_R
from .sensing import AREA, EPS0, GAP_CURVE, TipReading, coverage, layered_cstar, slosh_amp

CATS, CONT = list(CATEGORIES), list(CONTENTS)
_LIQ = np.array([CONTENTS[c]["liquid"] for c in CONT])
_RHO = np.array([CONTENTS[c]["density"] for c in CONT])
_EPS = np.array([CONTENTS[c]["eps"] for c in CONT])
_SIG = np.array([CONTENTS[c]["sigma"] for c in CONT])
_ZETA = np.array([CONTENTS[c]["zeta"] for c in CONT])
_TARE = np.array([CATEGORIES[c]["tare"] for c in CATS])
_TOL = np.array([CATEGORIES[c]["tol"] for c in CATS])
_CAP = np.array([CATEGORIES[c]["grip_cap"] for c in CATS])
_WT = np.array([WALLS[CATEGORIES[c]["wall"]]["t"] for c in CATS])
_WE = np.array([WALLS[CATEGORIES[c]["wall"]]["eps"] for c in CATS])
_METAL = np.array([WALLS[CATEGORIES[c]["wall"]]["metal"] for c in CATS])
_COIL = np.array([WALLS[CATEGORIES[c]["wall"]]["coil"] for c in CATS])


class Belief:
    T = 4.0                      # chosen on development objects

    def __init__(self, rng: np.random.Generator, n: int = 8000):
        self.n = n
        self.cat = rng.integers(0, len(CATS), n)
        p = np.where(_LIQ, 0.5 / _LIQ.sum(), 0.5 / (~_LIQ).sum())
        self.cont = rng.choice(len(CONT), n, p=p)
        # generic prior over fill: not the generator's mixture
        self.fill = np.where(np.array(CONT)[self.cont] == "empty", 0.0, rng.uniform(0, 1, n))
        self.frag = np.where(rng.random(n) < 0.05, rng.uniform(0, 0.6, n), 0.0)
        shell = _TARE[self.cat] + rng.normal(0, 1, n) * 1.5 * _TOL[self.cat]
        rho = _RHO[self.cont] * rng.normal(1, 0.08, n)
        self.mass = np.maximum(shell, 0.02) + rho * INNER_VOLUME_L * self.fill + self.frag
        # The fingertip model uses design values only: none of the simulated gain loss, extra gap or coil bias.
        self.gap = GAP_CURVE * rng.uniform(0.5, 2.0, n)
        # errors shared by every reading of one container: guessed ranges, wider than a datasheet would give
        self.gain = rng.uniform(0.7, 1.1, n)
        self.offset = rng.normal(0, 8.0, n)
        self.eps_scale = rng.uniform(0.7, 1.3, n)
        self.logw = np.zeros(n)          # all evidence
        self.logw_phys = np.zeros(n)     # measurements only: probing, weight checks and forces use this, never the VLM
        self.tip_ll = np.zeros(n)        # the fingertip's part of it

    # ------------------------------------------------------------- queries
    @staticmethod
    def _norm(logw):
        w = np.exp(logw - logw.max())
        return w / w.sum()

    @property
    def w(self):
        return self._norm(self.logw)

    @property
    def w_phys(self):
        return self._norm(self.logw_phys)

    def _measure(self, ll, tip=False):
        self.logw = self.logw + ll
        self.logw_phys = self.logw_phys + ll
        if tip:
            self.tip_ll = self.tip_ll + ll

    def forget_tip(self):
        """A second probe replaces the first: the same errors recur, so it is not independent evidence."""
        self._measure(-self.tip_ll)
        self.tip_ll = np.zeros(self.n)

    def p_liquid(self):
        return float(self.w[_LIQ[self.cont]].sum())

    def p_cat(self):
        return np.bincount(self.cat, self.w, len(CATS))

    def p_metal(self):
        return float(self.w_phys[_METAL[self.cat]].sum())

    def p_above(self, z):
        """Probability that the fill level is above height z."""
        return float(self.w_phys[self.fill * 0.14 + 0.005 > z].sum())

    def p_cat_phys(self):
        return np.bincount(self.cat, self.w_phys, len(CATS))

    def best_contents(self):
        return CONT[int(np.argmax(np.bincount(self.cont, self.w, len(CONT))))]

    def fill_mean(self):
        return float((self.w * self.fill).sum())

    def mass_stats(self, no_fragment=False):
        w = self.w * ((self.frag == 0) if no_fragment else 1)
        w = w / max(w.sum(), 1e-12)
        m = float((w * self.mass).sum())
        return m, float(np.sqrt(max((w * (self.mass - m) ** 2).sum(), 0)))

    def grip_cap(self):
        """Engineered limit of the weakest container type the measurements still allow."""
        return float(_CAP[self.p_cat_phys() > 0.05].min())

    def mass_phys(self):
        return float((self.w_phys * self.mass).sum())

    def mass_tail(self, m: float, sd: float = 0.03):
        """Two-sided probability of a weight this far from what touch predicts, if nothing is hidden inside."""
        w = self.w_phys * (self.frag == 0)
        w = w / max(w.sum(), 1e-12)
        z = (m - self.mass) / sd
        cdf = 0.5 * (1 + np.vectorize(erf)(np.clip(z, -6, 6) / np.sqrt(2)))
        c = float((w * cdf).sum())
        return 2 * min(c, 1 - c)

    # ------------------------------------------------------------- updates
    def vlm(self, claim, rel):
        """Weight by the VLM's claims, at the reliability measured on the development images."""
        if claim.category in CATS:
            self.logw += np.log(np.array([rel["category"][c][claim.category] for c in CATS]))[self.cat]
        k = CATS.index(claim.category) if claim.category in CATS else None
        table = rel["contents"].get(claim.category if k is not None else "any", rel["contents"]["any"])
        p_l, p_d = table["liquid"][claim.contents], table["dry"][claim.contents]
        self.logw += np.where(_LIQ[self.cont], np.log(p_l), np.log(p_d))

    def believe(self, claim):
        """Take the VLM's claims as fact: rule out every hypothesis that disagrees."""
        if claim.category in CATS:
            self.logw[self.cat != CATS.index(claim.category)] -= 1e9
        if claim.contents in ("liquid", "dry"):
            self.logw[_LIQ[self.cont] != (claim.contents == "liquid")] -= 1e9

    def weigh(self, m: float, sd: float = 0.03):
        self._measure(-0.5 * ((m - self.mass) / sd) ** 2)

    def coil(self, x: float):
        self._measure(-0.5 * ((x - _COIL[self.cat]) / 0.10) ** 2, tip=True)

    def slosh(self, x: float):
        """Residual sway after a shake (N). Handbook damping and the nominal shake; the floor is its expected value."""
        pred = slosh_amp(self.fill, _RHO[self.cont], _ZETA[self.cont], OBJ_R - _WT[self.cat]) + 0.01
        sd = np.sqrt(0.02 ** 2 + (0.4 * pred) ** 2)
        self._measure(-0.5 * ((x - pred) / sd) ** 2 - np.log(sd))

    def capacitance(self, r: TipReading):
        cov = coverage(self.fill, r.pad_z)                              # (n, taxels)
        full = layered_cstar(np.maximum(1, _EPS[self.cont] * self.eps_scale), _SIG[self.cont], _WT[self.cat], _WE[self.cat], self.gap)
        dry = layered_cstar(np.ones(self.n), np.zeros(self.n), _WT[self.cat], _WE[self.cat], self.gap)
        pred = cov[..., None] * full[:, None] + (1 - cov[..., None]) * dry[:, None]
        metal = _METAL[self.cat]                                        # a metal wall hides everything inside
        pred[metal] = (EPS0 * AREA * 1e15 / (2 * self.gap[metal]))[:, None, None]
        pred = self.gain[:, None, None] * pred + self.offset[:, None, None]
        sd = np.sqrt(8.0 ** 2 + (0.15 * np.abs(pred)) ** 2)
        ll = (-0.5 * ((r.cap - pred.real) / sd) ** 2 - 0.5 * ((r.loss + pred.imag) / sd) ** 2 - 2 * np.log(sd))
        ll = ll.sum((1, 2)) / self.T                                    # readings share errors: temper
        self._measure(ll, tip=True)
