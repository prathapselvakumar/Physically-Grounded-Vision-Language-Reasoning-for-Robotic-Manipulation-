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
from .sensing import AREA, EPS0, GAP_NOM, TipReading, coverage, layered_cstar

CATS, CONT = list(CATEGORIES), list(CONTENTS)
_LIQ = np.array([CONTENTS[c]["liquid"] for c in CONT])
_RHO = np.array([CONTENTS[c]["density"] for c in CONT])
_EPS = np.array([CONTENTS[c]["eps"] for c in CONT])
_SIG = np.array([CONTENTS[c]["sigma"] for c in CONT])
_TARE = np.array([CATEGORIES[c]["tare"] for c in CATS])
_TOL = np.array([CATEGORIES[c]["tol"] for c in CATS])
_CAP = np.array([CATEGORIES[c]["grip_cap"] for c in CATS])
_WT = np.array([WALLS[CATEGORIES[c]["wall"]]["t"] for c in CATS])
_WE = np.array([WALLS[CATEGORIES[c]["wall"]]["eps"] for c in CATS])
_METAL = np.array([WALLS[CATEGORIES[c]["wall"]]["metal"] for c in CATS])
_COIL = np.array([WALLS[CATEGORIES[c]["wall"]]["coil"] for c in CATS])


class Belief:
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
        self.gap = GAP_NOM * rng.uniform(0.7, 1.3, n)
        self.logw = np.zeros(n)

    # ------------------------------------------------------------- queries
    @property
    def w(self):
        w = np.exp(self.logw - self.logw.max())
        return w / w.sum()

    def p_liquid(self):
        return float(self.w[_LIQ[self.cont]].sum())

    def p_cat(self):
        return np.bincount(self.cat, self.w, len(CATS))

    def p_metal(self):
        return float(self.w[_METAL[self.cat]].sum())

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
        """Engineered limit of the weakest container type that is still plausible."""
        return float(_CAP[self.p_cat() > 0.05].min())

    def mass_tail(self, m: float, sd: float = 0.03):
        """Two-sided probability of a weight this far from the prediction, if nothing is hidden inside."""
        w = self.w * (self.frag == 0)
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

    def weigh(self, m: float, sd: float = 0.03):
        self.logw += -0.5 * ((m - self.mass) / sd) ** 2

    def coil(self, x: float):
        mu = _COIL[self.cat] + 0.3 * np.minimum(self.frag, 0.6)
        self.logw += -0.5 * ((x - mu) / 0.10) ** 2

    def capacitance(self, r: TipReading):
        cov = coverage(self.fill, r.pad_z)                              # (n, taxels)
        full = layered_cstar(_EPS[self.cont], _SIG[self.cont], _WT[self.cat], _WE[self.cat], self.gap)
        dry = layered_cstar(np.ones(self.n), np.zeros(self.n), _WT[self.cat], _WE[self.cat], self.gap)
        pred = 0.9 * (cov[..., None] * full[:, None] + (1 - cov[..., None]) * dry[:, None])
        metal = _METAL[self.cat]                                        # a metal wall hides everything inside
        pred[metal] = (EPS0 * AREA * 1e15 / (2 * self.gap[metal]))[:, None, None]
        sd = np.sqrt(6.0 ** 2 + (0.20 * np.abs(pred)) ** 2)
        ll = (-0.5 * ((r.cap - pred.real) / sd) ** 2 - 0.5 * ((r.loss + pred.imag) / sd) ** 2 - 2 * np.log(sd))
        ll = ll.sum((1, 2)) / 4.0                                       # readings share errors: temper
        self.logw += ll
