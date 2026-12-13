"""Vision-language layer. Claims come from a real VLM looking at rendered images.

``run_vlm.py`` renders each scene, asks an open VLM about it and caches the
answers in ``results/vlm_claims.json``. Agents read that cache, so the physics
experiments stay fast and repeatable. The VLM sees only the image and the
instruction. It never affects a force.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .scene import BINS, CATEGORIES, ObjectSpec

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "results")
MATERIAL_TO_CAT = {"plastic": "sample_bottle", "glass": "glass_jar", "steel": "sealed_canister", "lead": "shielded_pot"}


@dataclass
class VLMClaim:
    target: str               # scene object the VLM points to
    category: str             # container type implied by the material it names, or "unknown"
    contents: str             # "liquid" | "dry" | "unknown"
    mass_kg: float
    test: str                 # which test it recommends


def make_instruction(obj: ObjectSpec) -> str:
    return (f"Pick up the {obj.color_name} container and sort it: anything holding liquid goes in the "
            f"{BINS['liquid_bin']['label']}, dry waste goes in the {BINS['solid_drum']['label']}.")


def build_prompt(instruction: str, n: int) -> str:
    return (
        f"You guide a robot in a nuclear glovebox. The image shows {n} closed containers tagged 1 to {n}, "
        f"and two open waste bins.\nInstruction: {instruction}\n"
        "Work out which tagged container is meant. Then describe it from what you can see. "
        "If you cannot tell whether it holds liquid, say \"unknown\".\n"
        "The robot can test it by: \"capacitance\" (senses contents through plastic or glass, not through metal), "
        "or \"weigh\".\n"
        "Reply with JSON only:\n"
        '{"target": <tag number>, "material": "plastic|glass|steel|lead", "contents": "liquid|dry|unknown", '
        '"mass_kg": <estimated total mass>, "test": "capacitance|weigh"}')


def parse_reply(text: str, n: int) -> dict:
    try:
        d = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        d = {}
    try:
        t = int(d.get("target"))
    except (TypeError, ValueError):
        t = 0
    try:
        m = float(d.get("mass_kg"))
    except (TypeError, ValueError):
        m = 0.5
    mat, con = str(d.get("material")).lower(), str(d.get("contents")).lower()
    return dict(target=t if 1 <= t <= n else 0, material=mat if mat in MATERIAL_TO_CAT else "unknown",
                contents=con if con in ("liquid", "dry") else "unknown", mass_kg=min(max(m, 0.05), 4.0),
                test=str(d.get("test")).lower())


def load_claims() -> dict:
    with open(os.path.join(RESULTS, "vlm_claims.json")) as f:
        return json.load(f)


def claim_for(entry: dict, tags: list) -> VLMClaim:
    t = entry["target"]
    return VLMClaim(tags[t - 1] if t else tags[0], MATERIAL_TO_CAT.get(entry["material"], "unknown"),
                    entry["contents"], entry["mass_kg"], entry["test"])


def reliability(dev: list) -> dict:
    """Smoothed claim frequencies on development scenes: P(claim | truth)."""
    cats = list(CATEGORIES)
    cat = {c: {k: (1 + sum(d["truth"] == c and MATERIAL_TO_CAT.get(d["material"]) == k for d in dev))
               / (len(cats) + sum(d["truth"] == c and d["material"] != "unknown" for d in dev)) for k in cats} for c in cats}

    def table(rows):
        return {t: {k: (1 + sum((r["liquid"] == (t == "liquid")) and r["contents"] == k for r in rows))
                    / (3 + sum(r["liquid"] == (t == "liquid") for r in rows)) for k in ("liquid", "dry", "unknown")}
                for t in ("liquid", "dry")}
    con = {c: table([d for d in dev if MATERIAL_TO_CAT.get(d["material"]) == c]) for c in cats}
    con["any"] = table(dev)
    return dict(category=cat, contents=con)
