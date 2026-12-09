"""Weapon Event Wish.

5-star: 75% a featured weapon (guaranteed after a miss); a featured drop is your chosen
weapon half the time. Epitomized Path (since 5.0): any 5-star that is not the chosen
weapon gives one fate point, and at one fate point the next 5-star is the chosen weapon.

4-star: 75% a featured weapon (five of them), guaranteed after a miss. Off-rate 4-stars
are almost always characters (about 92.5%).
"""
from __future__ import annotations

import numpy as np

from .. import starglitter as sg
from ..batch import Batch
from ..config import Banner
from .base import BannerRules, FiveResult, FourResult, Tuning


class WeaponBanner(BannerRules):
    banner = Banner.WEAPON
    default_offrate_character = 0.925

    def five(self, b: Batch, is5: np.ndarray, rng: np.random.Generator, t: Tuning) -> FiveResult:
        m = is5.size
        forced = (b.fate_point >= 1) & t.epitomized_path
        featured = forced | b.guar5 | (rng.random(m) < 0.75)
        chosen = forced | (featured & (rng.random(m) < 0.5))

        b.fate_point = np.where(is5, np.where(chosen, 0, 1), b.fate_point)
        b.guar5 = np.where(is5, ~featured, b.guar5)
        glitter = np.where(is5, sg.FIVE_STAR_WEAPON, 0)
        return FiveResult(is5 & chosen, is5 & ~chosen, glitter, is5 & featured & ~chosen)

    def four(self, b: Batch, is4: np.ndarray, rng: np.random.Generator, t: Tuning) -> FourResult:
        m = is4.size
        hit = b.guar4 | (rng.random(m) < 0.75)
        featured = is4 & hit
        off = is4 & ~hit
        b.guar4 = np.where(is4, ~hit, b.guar4)

        off_char, off_weapon = self.split_offrate(off, rng, t.p_offrate_character)
        glitter = np.where(is4, sg.FOUR_STAR_WEAPON, 0)
        return FourResult(featured, np.zeros(m, bool), off_char, off_weapon, glitter)
