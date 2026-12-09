"""Request validation for the HTTP layer. Converts into the library's dataclasses."""
from __future__ import annotations

import json
import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from wishsim import Assumptions, Banner, PlanRequest, PlayerState, Resources, SimRequest, Unit
from wishsim.config import MAX_COPIES, MAX_REFINEMENT_COPIES, PRIMOGEMS_PER_FATE, RATES
from wishsim.plan import MAX_UNITS
from wishsim.precompute import RECOMMENDATIONS_FILE



def _tab_caps() -> dict[str, int]:
    """Wishes (fates + primogems / 160) one request may bring, per tab.

    Character and Weapon: the average cost of C2 / R1 from a fresh start, read from the
    precomputed recommendations (python -m wishsim.precompute); 500 until those exist.
    """
    caps = {"character": 500, "weapon": 500, "standard": 500}
    try:
        data = json.loads(RECOMMENDATIONS_FILE.read_text(encoding="utf-8"))["caps"]
        caps["character"] = math.ceil(data["character_c2_mean"])
        caps["weapon"] = math.ceil(data["weapon_r1_mean"])
    except (OSError, ValueError, KeyError):
        pass
    return caps


MAX_WISHES = _tab_caps()
# Whale mode: the average cost of C6 R5 on two characters (test run, 20k trials: 1,729 fates).
WHALE_MAX_WISHES = 1_730


class ResourcesIn(BaseModel):
    primogems: int = Field(0, ge=0, le=WHALE_MAX_WISHES * PRIMOGEMS_PER_FATE)
    intertwined_fates: int = Field(0, ge=0, le=WHALE_MAX_WISHES, description="Character and weapon banners")
    acquaint_fates: int = Field(0, ge=0, le=WHALE_MAX_WISHES, description="Standard banner")


def _check_wishes(fates: int, limit: int, hint: str) -> None:
    if fates > limit:
        raise ValueError(f"at most {limit:,} wishes (fates + primogems / 160) here, you have {fates:,}{hint}")


class PityIn(BaseModel):
    five_star: int = Field(0, ge=0, le=89)
    four_star: int = Field(0, ge=0, le=9)
    guaranteed_five_star: bool = False
    guaranteed_four_star: bool = False
    radiance_counter: int = Field(1, ge=0, le=3)
    fate_point: int = Field(0, ge=0, le=1)
    epitomized_path: bool = True


class CollectionIn(BaseModel):
    featured_copies: int = Field(0, ge=0, le=7, description="Copies of the target owned: 1 = C0 / R1, 7 = C6, 5 = R5")
    third_banner_four_star_copies: int = Field(0, ge=0, le=20)


class AdvancedIn(BaseModel):
    trials: int = Field(50_000, ge=1_000, le=200_000)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    win_rate_5050: float = Field(0.5, ge=0.3, le=0.7)
    radiance_chance_at_2: float = Field(0.10, ge=0.0, le=1.0)


class SimulateIn(BaseModel):
    banner: Literal["character", "weapon", "standard"]
    resources: ResourcesIn = ResourcesIn()
    pity: PityIn = PityIn()
    collection: CollectionIn = CollectionIn()
    goal_copies: int | None = Field(None, ge=1, le=14, description="Total copies wanted: 3 = C2 or R3; max 7 (C6) or 5 (R5)")
    advanced: AdvancedIn = AdvancedIn()

    @model_validator(mode="after")
    def _check_pity_for_banner(self) -> "SimulateIn":
        rates = RATES[Banner(self.banner)]
        if self.pity.five_star >= rates.hard5:
            raise ValueError(f"5-star pity on this banner is at most {rates.hard5 - 1}")
        if self.pity.four_star >= rates.hard4:
            raise ValueError(f"4-star pity on this banner is at most {rates.hard4 - 1}")
        req = self.to_request()
        req.validate_copies()
        _check_wishes(req.fates, MAX_WISHES[self.banner], ": use Whale mode for more")
        return self

    def to_request(self) -> SimRequest:
        return SimRequest(
            banner=Banner(self.banner),
            resources=Resources(self.resources.primogems, self.resources.intertwined_fates,
                                self.resources.acquaint_fates),
            state=PlayerState(
                pity5=self.pity.five_star, pity4=self.pity.four_star,
                guaranteed5=self.pity.guaranteed_five_star, guaranteed4=self.pity.guaranteed_four_star,
                radiance_counter=self.pity.radiance_counter, fate_point=self.pity.fate_point,
                epitomized_path=self.pity.epitomized_path,
                featured_copies=self.collection.featured_copies,
                third_4star_copies=self.collection.third_banner_four_star_copies,
            ),
            assumptions=Assumptions(self.advanced.win_rate_5050, self.advanced.radiance_chance_at_2),
            goal_copies=self.goal_copies,
            trials=self.advanced.trials,
            seed=self.advanced.seed,
        )


class CharacterPityIn(BaseModel):
    five_star: int = Field(0, ge=0, le=RATES[Banner.CHARACTER].hard5 - 1)
    four_star: int = Field(0, ge=0, le=RATES[Banner.CHARACTER].hard4 - 1)
    guaranteed_five_star: bool = False
    guaranteed_four_star: bool = False
    radiance_counter: int = Field(1, ge=0, le=3)


class WeaponPityIn(BaseModel):
    five_star: int = Field(0, ge=0, le=RATES[Banner.WEAPON].hard5 - 1)
    four_star: int = Field(0, ge=0, le=RATES[Banner.WEAPON].hard4 - 1)
    guaranteed_five_star: bool = False
    guaranteed_four_star: bool = False
    fate_point: int = Field(0, ge=0, le=1, description="Fate point on the first weapon in the plan")


class UnitIn(BaseModel):
    """Copies: 0 = not owned, 1 = C0 / R1, 7 = C6, 5 = R5."""

    char_owned: int = Field(0, ge=0, le=MAX_COPIES)
    char_goal: int = Field(1, ge=0, le=MAX_COPIES, description="Total copies wanted; at most owned to skip")
    weapon_owned: int = Field(0, ge=0, le=MAX_REFINEMENT_COPIES)
    weapon_goal: int = Field(0, ge=0, le=MAX_REFINEMENT_COPIES, description="0 = skip the weapon")


class PlanIn(BaseModel):
    resources: ResourcesIn = ResourcesIn()
    character_pity: CharacterPityIn = CharacterPityIn()
    weapon_pity: WeaponPityIn = WeaponPityIn()
    units: list[UnitIn] = Field(default_factory=lambda: [UnitIn()], min_length=1, max_length=MAX_UNITS)
    advanced: AdvancedIn = AdvancedIn()

    @model_validator(mode="after")
    def _check(self) -> "PlanIn":
        req = self.to_request()
        req.validate()
        _check_wishes(req.fates, WHALE_MAX_WISHES, "")
        return self

    def to_request(self) -> PlanRequest:
        c, w = self.character_pity, self.weapon_pity
        return PlanRequest(
            resources=Resources(self.resources.primogems, self.resources.intertwined_fates, 0),
            character=PlayerState(pity5=c.five_star, pity4=c.four_star, guaranteed5=c.guaranteed_five_star,
                                  guaranteed4=c.guaranteed_four_star, radiance_counter=c.radiance_counter),
            weapon=PlayerState(pity5=w.five_star, pity4=w.four_star, guaranteed5=w.guaranteed_five_star,
                               guaranteed4=w.guaranteed_four_star, fate_point=w.fate_point),
            units=[Unit(u.char_owned, u.char_goal, u.weapon_owned, u.weapon_goal) for u in self.units],
            assumptions=Assumptions(self.advanced.win_rate_5050, self.advanced.radiance_chance_at_2),
            trials=self.advanced.trials,
            seed=self.advanced.seed,
        )
