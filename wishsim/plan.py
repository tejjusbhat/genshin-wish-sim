"""Whale mode: plan one or two characters and their signature weapons on one budget.

Order of pulls (milestones):
  1. every character to C0 and every weapon to R1, unit by unit (A, weapon A, B, weapon B)
  2. then each unit to its goal (A, weapon A, B, weapon B), only where the goal is higher

Character banners share pity and the 50/50 state, so it carries from A to B. The weapon
banner has its own pity; Epitomized Path is switched to the next weapon (fate point back
to 0) when the plan moves on. Both weapons are assumed to be featured together, so pulling
the other featured weapon while pathing one counts toward it. Starglitter is one pool.

Every trial runs the whole plan; the cumulative cost at each milestone answers both
"what does it cost" and "how far does my budget get".
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from .banners import get_rules
from .batch import Batch
from .config import MAX_COPIES, MAX_REFINEMENT_COPIES, Banner
from .engine import SAFETY_CAP, make_tuning, wish_once
from .models import Assumptions, PlayerState, Resources

MAX_UNITS = 2
UNIT_NAMES = "AB"
# Fields that carry from one milestone to the next on the same banner.
_CARRY = ("pity5", "pity4", "guar5", "guar4", "radiance", "fate_point", "owned_third")


@dataclass
class Unit:
    """One character and their signature weapon. Copies: 0 = not owned, 1 = C0 / R1."""

    char_owned: int = 0
    char_goal: int = 1      # 1..7 (C0..C6); equal to char_owned to skip the character
    weapon_owned: int = 0
    weapon_goal: int = 0    # 0 = skip the weapon, 1..5 (R1..R5)


@dataclass(frozen=True)
class Milestone:
    banner: Banner
    unit: int
    copies: int

    @property
    def label(self) -> str:
        name = UNIT_NAMES[self.unit]
        if self.banner is Banner.CHARACTER:
            return f"{name} C{self.copies - 1}"
        return f"{name} R{self.copies}"


@dataclass
class PlanRequest:
    resources: Resources = field(default_factory=Resources)
    character: PlayerState = field(default_factory=PlayerState)  # character banner pity and 50/50 state
    weapon: PlayerState = field(default_factory=PlayerState)     # weapon banner pity and fate point
    units: list[Unit] = field(default_factory=lambda: [Unit()])
    assumptions: Assumptions = field(default_factory=Assumptions)
    trials: int = 50_000
    seed: int | None = None

    @property
    def fates(self) -> int:
        return self.resources.fates_for(Banner.CHARACTER)

    def milestones(self) -> list[Milestone]:
        first, rest = [], []
        for i, u in enumerate(self.units):
            if u.char_goal >= 1 and u.char_owned < 1:
                first.append(Milestone(Banner.CHARACTER, i, 1))
            if u.weapon_goal >= 1 and u.weapon_owned < 1:
                first.append(Milestone(Banner.WEAPON, i, 1))
        for i, u in enumerate(self.units):
            if u.char_goal > max(u.char_owned, 1):
                rest.append(Milestone(Banner.CHARACTER, i, u.char_goal))
            if u.weapon_goal > max(u.weapon_owned, 1):
                rest.append(Milestone(Banner.WEAPON, i, u.weapon_goal))
        return first + rest

    def validate(self) -> None:
        if not 1 <= len(self.units) <= MAX_UNITS:
            raise ValueError(f"plan 1 to {MAX_UNITS} characters")
        for name, u in zip(UNIT_NAMES, self.units):
            if not 0 <= u.char_owned <= MAX_COPIES or not 0 <= u.char_goal <= MAX_COPIES:
                raise ValueError(f"character {name}: constellations go from C0 to C6")
            if not 0 <= u.weapon_owned <= MAX_REFINEMENT_COPIES or not 0 <= u.weapon_goal <= MAX_REFINEMENT_COPIES:
                raise ValueError(f"weapon {name}: refinements go from R1 to R5")
        if not self.milestones():
            raise ValueError("nothing to pull for: set a goal above what you own")
        if self.trials < 1:
            raise ValueError("trials must be positive")


@dataclass
class PlanOutcome:
    milestones: list[Milestone]
    paid: np.ndarray      # (milestones, trials): fates you supply to reach each milestone, cumulative
    bonus: np.ndarray     # starglitter fates won over the whole plan, per trial
    bonus_steps: np.ndarray | None = None  # (milestones, trials): starglitter fates won by each milestone


def run_plan(req: PlanRequest, *, use_starglitter: bool = True, seed: int | None = None,
             steps: list[Milestone] | None = None) -> PlanOutcome:
    """`steps` overrides the plan's milestones (the precompute uses one step per copy)."""
    rng = np.random.default_rng(seed)
    n = req.trials
    steps = req.milestones() if steps is None else steps
    state = {Banner.CHARACTER: Batch.new(n, req.character, 0), Banner.WEAPON: Batch.new(n, req.weapon, 0),
             Banner.STANDARD: Batch.new(n, req.character, 0)}
    owned = {(Banner.CHARACTER, i): np.full(n, u.char_owned, np.int64) for i, u in enumerate(req.units)}
    owned |= {(Banner.WEAPON, i): np.full(n, u.weapon_owned, np.int64) for i, u in enumerate(req.units)}
    owned |= {(Banner.STANDARD, i): np.zeros(n, np.int64) for i in range(len(req.units))}
    wanted_weapons = {i for i, u in enumerate(req.units) if u.weapon_goal > u.weapon_owned}
    glitter = np.zeros(n, np.int64)
    bonus = np.zeros(n, np.int64)
    wishes = np.zeros(n, np.int64)
    paid = np.zeros((len(steps), n), np.int64)
    bonus_steps = np.zeros((len(steps), n), np.int64)
    path = steps[next((k for k, s in enumerate(steps) if s.banner is Banner.WEAPON), 0)].unit

    for k, step in enumerate(steps):
        rules = get_rules(step.banner)
        tune = make_tuning(rules, req.assumptions, epitomized_path=True)
        store = state[step.banner]
        if step.banner is Banner.WEAPON and step.unit != path:
            store.fate_point[:] = 0  # switching Epitomized Path resets the fate point
            path = step.unit
        mine = owned[(step.banner, step.unit)]
        other = next((owned[(Banner.WEAPON, j)] for j in wanted_weapons if j != step.unit), None) \
            if step.banner is Banner.WEAPON else None

        batch = replace(store, ids=np.arange(n), owned5=mine.copy(), glitter=glitter.copy(), bonus=bonus.copy())
        bonus_before = bonus.copy()
        batch = batch.select(batch.owned5 < step.copies)
        count = 0
        while batch.size:
            count += 1
            five, before = wish_once(batch, rules, tune, rng, use_starglitter)
            wishes[batch.ids] += 1
            if step.banner is not Banner.CHARACTER:
                batch.owned5 += five.target  # character rules count copies themselves
            if other is not None and five.alt is not None:
                np.add.at(other, batch.ids[five.alt], 1)
            done = batch.owned5 >= step.copies
            if count >= SAFETY_CAP:
                done[:] = True
            if done.any():
                i = batch.ids[done]
                for name in _CARRY:
                    getattr(store, name)[i] = getattr(batch, name)[done]
                mine[i] = batch.owned5[done]
                glitter[i] = batch.glitter[done]
                bonus[i] = batch.bonus[done]
                bonus_before[i] = before[done]
            batch = batch.select(~done)
        # fates won back on the winning wish itself cannot pay for it
        paid[k] = np.maximum(0, wishes - bonus_before)
        bonus_steps[k] = bonus
    if len(steps) > 1:
        paid = np.maximum.accumulate(paid, axis=0)
    return PlanOutcome(steps, paid, bonus, bonus_steps)
