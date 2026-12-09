"""Masterless Starglitter rewards.

Every 5 starglitter can be exchanged for one more fate of the banner's type
(Paimon's Bargains, no monthly limit), which is what lets a run keep pulling.
"""
from __future__ import annotations

import numpy as np

from .config import MAX_COPIES

# 4-star
FOUR_STAR_WEAPON = 2
FOUR_STAR_DUPLICATE = 2        # character duplicate, C1-C6
FOUR_STAR_MAXED = 5            # character duplicate after C6
# 5-star
FIVE_STAR_WEAPON = 10
FIVE_STAR_DUPLICATE = 10       # character duplicate, C1-C6
FIVE_STAR_MAXED = 25           # character duplicate after C6
# A first copy of a character gives nothing.


def character_copy(owned: np.ndarray, duplicate: int, maxed: int) -> np.ndarray:
    """Starglitter for pulling a character you already own `owned` copies of."""
    return np.where(owned == 0, 0, np.where(owned < MAX_COPIES, duplicate, maxed))
