"""Character Event Wish.

5-star: 50/50 for the featured character, guaranteed after a loss, with the post-5.0
Capturing Radiance counter on top. Counter model (OneBST, 4M pulls):

    * +1 on a lost 50/50, -1 (floor 0) on a won one, only on real 50/50s
    * counter 3: the next 50/50 is a guaranteed win; counter 2: a small chance
    * Capturing Radiance resets the counter to 1

4-star: 50% a featured character (guaranteed after a miss), three of them with equal
odds. Off-rate 4-stars are mostly weapons (about 85%) despite what the wish details say.
"""
from __future__ import annotations

import numpy as np

from .. import starglitter as sg
from ..batch import Batch
from ..config import Banner
from .base import BannerRules, FiveResult, FourResult, Tuning

BANNER_4STAR_CHARACTERS = 3
MAXED_BANNER_4STARS = 2  # the player already owns two of the three at C6


class CharacterBanner(BannerRules):
    banner = Banner.CHARACTER
    default_offrate_character = 0.15

    def five(self, b: Batch, is5: np.ndarray, rng: np.random.Generator, t: Tuning) -> FiveResult:
        m = is5.size
        radiance = ((b.radiance == 3) | ((b.radiance == 2) & (rng.random(m) < t.p_radiance_at_2))) & ~b.guar5
        win = b.guar5 | radiance | (rng.random(m) < t.p_win_5050)

        real_5050 = is5 & ~b.guar5
        moved = np.where(radiance, 1, np.where(win, np.maximum(b.radiance - 1, 0), b.radiance + 1))
        b.radiance = np.where(real_5050, moved, b.radiance)
        b.guar5 = np.where(is5, ~win, b.guar5)

        target, other = is5 & win, is5 & ~win
        glitter = (np.where(target, sg.character_copy(b.owned5, sg.FIVE_STAR_DUPLICATE, sg.FIVE_STAR_MAXED), 0)
                   + np.where(other, sg.FIVE_STAR_DUPLICATE, 0))
        b.owned5 = b.owned5 + target
        return FiveResult(target, other, glitter)

    def four(self, b: Batch, is4: np.ndarray, rng: np.random.Generator, t: Tuning) -> FourResult:
        m = is4.size
        hit = b.guar4 | (rng.random(m) < 0.5)
        which = rng.integers(0, BANNER_4STAR_CHARACTERS, m)
        featured = is4 & hit
        third = featured & (which == BANNER_4STAR_CHARACTERS - 1)
        banner_glitter = np.where(which < MAXED_BANNER_4STARS, sg.FOUR_STAR_MAXED,
                                  sg.character_copy(b.owned_third, sg.FOUR_STAR_DUPLICATE, sg.FOUR_STAR_MAXED))
        off = is4 & ~hit
        b.owned_third = b.owned_third + third
        b.guar4 = np.where(is4, ~hit, b.guar4)

        off_char, off_weapon = self.split_offrate(off, rng, t.p_offrate_character)
        glitter = np.where(featured, banner_glitter, 0) + np.where(off, sg.FOUR_STAR_DUPLICATE, 0)
        return FourResult(featured, third, off_char, off_weapon, glitter)
