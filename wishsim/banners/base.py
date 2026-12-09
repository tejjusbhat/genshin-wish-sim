"""Interface every banner implements: what a 5-star / 4-star drop turns into."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import NamedTuple

import numpy as np

from ..batch import Batch
from ..config import RATES, Banner, Rates


class Tuning(NamedTuple):
    p_win_5050: float
    p_radiance_at_2: float
    p_offrate_character: float
    epitomized_path: bool


class FiveResult(NamedTuple):
    target: np.ndarray    # the 5-star you are after (featured char / chosen weapon)
    other: np.ndarray     # any other 5-star
    glitter: np.ndarray   # starglitter earned this pull
    alt: np.ndarray | None = None  # weapon banner: the other featured weapon (not the chosen one)


class FourResult(NamedTuple):
    featured: np.ndarray
    third: np.ndarray     # the one non-max banner 4-star character
    offrate_char: np.ndarray
    offrate_weapon: np.ndarray
    glitter: np.ndarray


class BannerRules(ABC):
    banner: Banner
    default_offrate_character: float

    @property
    def rates(self) -> Rates:
        return RATES[self.banner]

    @abstractmethod
    def five(self, b: Batch, is5: np.ndarray, rng: np.random.Generator, t: Tuning) -> FiveResult:
        """Resolve 5-star drops. May update guarantee / counter / ownership state on `b`."""

    @abstractmethod
    def four(self, b: Batch, is4: np.ndarray, rng: np.random.Generator, t: Tuning) -> FourResult:
        """Resolve 4-star drops."""

    @staticmethod
    def split_offrate(off: np.ndarray, rng: np.random.Generator, p_character: float):
        is_char = rng.random(off.size) < p_character
        return off & is_char, off & ~is_char
