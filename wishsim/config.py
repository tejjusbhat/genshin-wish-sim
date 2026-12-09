"""Static game data: banners, currencies and the pity rate tables.

Rate model: genshin-wishes.com (the same one hutaobot.moe's gacha calculator uses).
For the n-th pull since the last drop of a rarity:

    p(n) = base + step * max(0, n - soft + 1), capped at 1

so the first soft-pity pull already carries one `step` of extra probability.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np

PRIMOGEMS_PER_FATE = 160
STARGLITTER_PER_FATE = 5
MAX_COPIES = 7  # C0 .. C6 is seven copies of a character
MAX_REFINEMENT_COPIES = 5  # R1 .. R5 is five copies of a weapon


class FateType(str, Enum):
    """Wish currencies. Each banner only accepts one of them."""

    INTERTWINED = "intertwined"  # Character Event Wish, Weapon Event Wish
    ACQUAINT = "acquaint"        # Wanderlust Invocation (standard banner)

    @property
    def label(self) -> str:
        return {"intertwined": "Intertwined Fate", "acquaint": "Acquaint Fate"}[self.value]


class Banner(str, Enum):
    CHARACTER = "character"
    WEAPON = "weapon"
    STANDARD = "standard"

    @property
    def label(self) -> str:
        return {
            "character": "Character Event Wish",
            "weapon": "Weapon Event Wish",
            "standard": "Wanderlust Invocation",
        }[self.value]

    @property
    def fate_type(self) -> FateType:
        return FateType.ACQUAINT if self is Banner.STANDARD else FateType.INTERTWINED

    @property
    def max_copies(self) -> int | None:
        """Copies that still count: C0-C6 is 7, R1-R5 is 5. The standard banner has no target."""
        return {"character": MAX_COPIES, "weapon": MAX_REFINEMENT_COPIES, "standard": None}[self.value]


@dataclass(frozen=True)
class Rates:
    """5-star and 4-star pity curves for one banner."""

    base5: float
    soft5: int
    step5: float
    base4: float
    soft4: int
    step4: float

    def five_star(self, pulls: np.ndarray) -> np.ndarray:
        return np.minimum(self.base5 + self.step5 * np.maximum(0, pulls - self.soft5 + 1), 1.0)

    def four_star(self, pulls: np.ndarray) -> np.ndarray:
        return np.minimum(self.base4 + self.step4 * np.maximum(0, pulls - self.soft4 + 1), 1.0)

    @property
    def hard5(self) -> int:
        """First pull on which the 5-star chance reaches 100%."""
        return self.soft5 - 1 + math.ceil((1 - self.base5) / self.step5)

    @property
    def hard4(self) -> int:
        return self.soft4 - 1 + math.ceil((1 - self.base4) / self.step4)


_EVENT_CHARACTER = Rates(base5=.006, soft5=74, step5=.06, base4=.051, soft4=9, step4=.51)
_EVENT_WEAPON = Rates(base5=.007, soft5=63, step5=.07, base4=.06, soft4=8, step4=.60)

RATES: dict[Banner, Rates] = {
    Banner.CHARACTER: _EVENT_CHARACTER,
    Banner.WEAPON: _EVENT_WEAPON,
    Banner.STANDARD: _EVENT_CHARACTER,
}
