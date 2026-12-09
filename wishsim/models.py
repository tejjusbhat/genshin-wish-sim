"""Plain dataclasses describing a simulation request. No web framework in here."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import PRIMOGEMS_PER_FATE, RATES, Banner


@dataclass
class Resources:
    primogems: int = 0
    intertwined_fates: int = 0
    acquaint_fates: int = 0

    def fates_for(self, banner: Banner) -> int:
        """Wishes available on `banner`; primogems convert to either fate type at 160 each."""
        owned = self.acquaint_fates if banner is Banner.STANDARD else self.intertwined_fates
        return owned + self.primogems // PRIMOGEMS_PER_FATE


@dataclass
class PlayerState:
    """Where the player stands on the banner before the first wish."""

    pity5: int = 0
    pity4: int = 0
    guaranteed5: bool = False        # next 5-star is the featured one
    guaranteed4: bool = False        # next 4-star is a featured one
    radiance_counter: int = 1        # Capturing Radiance counter, 0-3 (character banner)
    fate_point: int = 0              # Epitomized Path fate point, 0-1 (weapon banner)
    epitomized_path: bool = True     # chart a course for the target weapon
    featured_copies: int = 0         # copies of the featured 5-star already owned
    third_4star_copies: int = 0      # copies of the one banner 4-star character that is not C6


@dataclass
class Assumptions:
    """Model knobs that are measured or guessed rather than published."""

    p_win_5050: float = 0.5
    p_radiance_at_2: float = 0.10    # makes the long-run 50/50 win rate about 55%
    p_offrate_character: float | None = None  # None: banner default


@dataclass
class SimRequest:
    banner: Banner
    resources: Resources = field(default_factory=Resources)
    state: PlayerState = field(default_factory=PlayerState)
    assumptions: Assumptions = field(default_factory=Assumptions)
    goal_copies: int | None = None   # total copies wanted; None = just spend the fates
    trials: int = 50_000
    seed: int | None = None

    @property
    def fates(self) -> int:
        return self.resources.fates_for(self.banner)

    @property
    def copies_room(self) -> int | None:
        """New copies of the target that still count (up to C6 / R5); None on the standard banner."""
        cap = self.banner.max_copies
        return None if cap is None else cap - self.state.featured_copies

    @property
    def copies_needed(self) -> int | None:
        """New copies to pull to reach `goal_copies` (at least 1 once a goal is set)."""
        if self.goal_copies is None:
            return None
        return max(1, self.goal_copies - self.state.featured_copies)

    def validate(self) -> None:
        rates = RATES[self.banner]
        s = self.state
        if not 0 <= s.pity5 < rates.hard5:
            raise ValueError(f"5-star pity must be between 0 and {rates.hard5 - 1}")
        if not 0 <= s.pity4 < rates.hard4:
            raise ValueError(f"4-star pity must be between 0 and {rates.hard4 - 1}")
        if s.radiance_counter not in (0, 1, 2, 3):
            raise ValueError("Capturing Radiance counter must be 0-3")
        if s.fate_point not in (0, 1):
            raise ValueError("fate point must be 0 or 1")
        if s.featured_copies < 0 or s.third_4star_copies < 0:
            raise ValueError("owned copies cannot be negative")
        self.validate_copies()
        if self.goal_copies is None and self.fates < 1:
            raise ValueError("no wishes to spend: add primogems or fates, or set a goal")
        if self.trials < 1:
            raise ValueError("trials must be positive")

    def validate_copies(self) -> None:
        """Constellations stop at C6 (7 copies) and refinements at R5 (5 copies)."""
        s = self.state
        cap = self.banner.max_copies
        if cap is None:
            return
        level = "C6" if self.banner is Banner.CHARACTER else "R5"
        if s.featured_copies > cap:
            raise ValueError(f"owned copies cannot be more than {cap} ({level})")
        goal = self.goal_copies
        if goal is None:
            return
        if goal > cap:
            raise ValueError(f"the goal cannot be past {level} ({cap} copies)")
        if goal <= s.featured_copies:
            raise ValueError("you already own that many copies: pick a higher goal")
