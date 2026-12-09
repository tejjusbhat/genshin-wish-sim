"""Per-trial state. Every trial advances in lock-step as a numpy array."""
from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np

from .models import PlayerState

# Result tallies accumulated while a trial runs.
TALLIES = ("n5", "target5", "other5", "n4", "featured4", "third4", "offrate_char", "offrate_weapon")


@dataclass
class Batch:
    ids: np.ndarray
    pity5: np.ndarray
    pity4: np.ndarray
    guar5: np.ndarray
    guar4: np.ndarray
    radiance: np.ndarray
    fate_point: np.ndarray
    owned5: np.ndarray
    owned_third: np.ndarray
    glitter: np.ndarray       # starglitter not yet exchanged
    bonus: np.ndarray         # fates obtained from starglitter so far
    left: np.ndarray          # fates still to spend (budget mode)
    n5: np.ndarray
    target5: np.ndarray
    other5: np.ndarray
    n4: np.ndarray
    featured4: np.ndarray
    third4: np.ndarray
    offrate_char: np.ndarray
    offrate_weapon: np.ndarray

    @classmethod
    def new(cls, trials: int, state: PlayerState, fates: int) -> "Batch":
        full = lambda v, dt=np.int64: np.full(trials, v, dtype=dt)  # noqa: E731
        zero = lambda: np.zeros(trials, dtype=np.int64)  # noqa: E731
        return cls(
            ids=np.arange(trials), pity5=full(state.pity5), pity4=full(state.pity4),
            guar5=full(state.guaranteed5, bool), guar4=full(state.guaranteed4, bool),
            radiance=full(state.radiance_counter), fate_point=full(state.fate_point),
            owned5=full(state.featured_copies), owned_third=full(state.third_4star_copies),
            glitter=zero(), bonus=zero(), left=full(fates),
            **{name: zero() for name in TALLIES},
        )

    @property
    def size(self) -> int:
        return self.ids.size

    def select(self, mask: np.ndarray) -> "Batch":
        return Batch(**{f.name: getattr(self, f.name)[mask] for f in fields(self)})
