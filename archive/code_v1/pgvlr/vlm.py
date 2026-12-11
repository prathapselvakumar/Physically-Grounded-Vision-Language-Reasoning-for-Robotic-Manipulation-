"""Vision-language layer: instruction grounding and semantic physical priors.

``MockVLM`` stands in for a real vision-language model so that the
simulation runs offline and reproducibly. It behaves the way a capable VLM
would on this scene:

* it resolves the referring expression ("the grey canister") to an object,
* it reads the sorting rule from the instruction,
* it gives *semantic* priors on physical properties (typical mass, friction,
  a conservative crush limit) from appearance and common sense, and
* it guesses from appearance whether a container holds liquid. That guess is
  only as good as the view: decent through clear glass, weak through
  translucent plastic, and chance level for opaque metal.

The point of the project is that these priors are *hypotheses*. The agent
has to check them against physical interaction before trusting them.

To use a real VLM, implement :class:`VLMInterface` and return the same
dataclasses. ``build_prompt`` gives a prompt and JSON schema for that.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional

import numpy as np

from .scene import BINS, CATEGORIES, ObjectSpec


@dataclass
class TaskSpec:
    target: str                 # object name in the scene
    target_phrase: str          # referring expression from the instruction
    rule: Dict[str, str]        # {"liquid": bin, "dry": bin}


@dataclass
class SemanticPrior:
    category: str
    material: str               # wall material as the VLM names it
    mass_kg: float              # typical mass
    friction: float             # typical friction coefficient
    crush_safe_N: float         # conservative max pad force
    liquid_guess: bool          # does it look like it contains liquid?
    liquid_conf: float          # confidence in that guess
    sensing_note: str           # modality advice derived from material physics


class VLMInterface:
    def ground(self, instruction: str, objects: List[ObjectSpec]) -> TaskSpec: ...
    def prior(self, obj: ObjectSpec) -> SemanticPrior: ...


# What a VLM might say about each category (typical values plus conservative fragility).
_SEMANTIC = {
    "sample_bottle":   dict(material="plastic", mass=0.30, friction=0.40, crush=24.0, view_acc=0.65),
    "glass_jar":       dict(material="glass",   mass=0.55, friction=0.35, crush=17.0, view_acc=0.85),
    "sealed_canister": dict(material="steel",   mass=0.80, friction=0.30, crush=60.0, view_acc=0.50),
    "shielded_pot":    dict(material="lead",    mass=2.00, friction=0.35, crush=76.0, view_acc=0.50),
}
_SENSING_NOTE = {
    "plastic": "Dielectric wall: capacitive taxels see through it; use them for level and liquid type.",
    "glass": "Dielectric wall: capacitive taxels see through it; fragile, keep pad force low.",
    "steel": "Conductive wall shields the capacitive field (Faraday cage): contents are electrically "
             "invisible; rely on inductive check of the wall and weigh the container by lifting it.",
    "lead": "Conductive wall shields the capacitive field; very heavy shell; weigh before transport.",
}


class MockVLM(VLMInterface):
    def __init__(self, rng: np.random.Generator):
        self.rng = rng

    # ---------------------------------------------------------------- ground
    def ground(self, instruction: str, objects: List[ObjectSpec]) -> TaskSpec:
        text = instruction.lower()
        best, best_score = None, -1
        for o in objects:
            words = set(CATEGORIES[o.category]["label"].split()) | {o.color_name}
            words |= {"canister"} if o.category == "sealed_canister" else set()
            words |= {"bottle"} if o.category == "sample_bottle" else set()
            score = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", text))
            if score > best_score:
                best, best_score = o, score
        m = re.search(r"(pick up|take|move|sort) (the )?(?P<np>[a-z\- ]+?)( and| into| to|,|$)", text)
        phrase = m.group("np") if m else best.category
        rule = {"liquid": "liquid_bin", "dry": "solid_drum"}
        return TaskSpec(target=best.name, target_phrase=phrase, rule=rule)

    # ----------------------------------------------------------------- prior
    def prior(self, obj: ObjectSpec) -> SemanticPrior:
        s = _SEMANTIC[obj.category]
        correct = self.rng.random() < s["view_acc"]
        guess = obj.has_liquid if correct else (not obj.has_liquid)
        return SemanticPrior(category=obj.category, material=s["material"], mass_kg=s["mass"],
                             friction=s["friction"], crush_safe_N=s["crush"], liquid_guess=bool(guess),
                             liquid_conf=s["view_acc"], sensing_note=_SENSING_NOTE[s["material"]])


def make_instruction(obj: ObjectSpec) -> str:
    label = CATEGORIES[obj.category]["label"]
    return (f"Pick up the {obj.color_name} {label} and sort it: anything holding liquid goes in the "
            f"{BINS['liquid_bin']['label']}, dry waste goes in the {BINS['solid_drum']['label']}.")


def build_prompt(instruction: str) -> str:
    """Prompt for a real VLM, given a camera image of the cell (sent separately)."""
    schema = {
        "target": "<object id>",
        "rule": {"liquid": "liquid_bin", "dry": "solid_drum"},
        "prior": asdict(SemanticPrior("<category>", "<material>", 0.0, 0.0, 0.0, False, 0.0, "<note>")),
    }
    return (
        "You control a robot in a nuclear glovebox. Look at the image and the instruction.\n"
        f"Instruction: {instruction}\n"
        "1. Identify the target object.\n"
        "2. Give physical priors: wall material, typical mass, friction, and a conservative maximum "
        "finger force that will not damage it.\n"
        "3. Say whether it appears to hold liquid and how confident you are.\n"
        "4. Say which fingertip sensing modality will work through this wall material and why.\n"
        "These are hypotheses that the robot will test by touch. Mark anything you cannot see.\n"
        f"Answer with JSON only, in this shape: {json.dumps(schema)}"
    )
