"""Wanderlust Invocation (standard banner).

Same pity curves as the character banner, no featured item: every 5-star counts as a
hit and every 4-star is just a 4-star. Character-versus-weapon balancing on this banner
is not modelled, so the 4-star split is not reported.
"""
from __future__ import annotations

import numpy as np

from .. import starglitter as sg
from ..batch import Batch
from ..config import Banner
from .base import BannerRules, FiveResult, FourResult, Tuning


class StandardBanner(BannerRules):
    banner = Banner.STANDARD
    default_offrate_character = 0.5

    def five(self, b: Batch, is5: np.ndarray, rng: np.random.Generator, t: Tuning) -> FiveResult:
        # Character or weapon, a non-max duplicate or a weapon is worth 10 either way.
        return FiveResult(is5.copy(), np.zeros(is5.size, bool), np.where(is5, sg.FIVE_STAR_WEAPON, 0))

    def four(self, b: Batch, is4: np.ndarray, rng: np.random.Generator, t: Tuning) -> FourResult:
        none = np.zeros(is4.size, bool)
        return FourResult(none, none, none, none, np.where(is4, sg.FOUR_STAR_WEAPON, 0))
