"""The vectorised Monte Carlo loop.

All trials advance one wish at a time. Finished trials are written to the result arrays
and dropped from the batch, so the loop gets cheaper as it goes.

Two ways to stop a trial:
  budget  - spend `request.fates` wishes (plus any fates won back through starglitter)
  target  - keep wishing until `request.copies_needed` copies of the target 5-star land
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .banners import get_rules
from .banners.base import Tuning
from .batch import TALLIES, Batch
from .config import STARGLITTER_PER_FATE
from .models import SimRequest

SAFETY_CAP = 5_000  # wishes per trial; never reached with real rates


@dataclass
class Outcome:
    """One value per trial."""

    pulls: np.ndarray    # wishes actually made
    bonus: np.ndarray    # of which came from starglitter
    paid: np.ndarray     # fates you had to supply (target mode)
    tallies: dict[str, np.ndarray]

    @classmethod
    def empty(cls, trials: int) -> "Outcome":
        z = lambda: np.zeros(trials, dtype=np.int64)  # noqa: E731
        return cls(z(), z(), z(), {name: z() for name in TALLIES})


def make_tuning(rules, a, epitomized_path: bool) -> Tuning:
    return Tuning(
        p_win_5050=a.p_win_5050,
        p_radiance_at_2=a.p_radiance_at_2,
        p_offrate_character=(a.p_offrate_character if a.p_offrate_character is not None
                             else rules.default_offrate_character),
        epitomized_path=epitomized_path,
    )


def wish_once(batch: Batch, rules, tune: Tuning, rng: np.random.Generator, use_starglitter: bool):
    """Make one wish for every trial in `batch`. Returns the 5-star result and the bonus before it."""
    rates = rules.rates
    x = rng.random(batch.size)
    batch.pity5 += 1
    batch.pity4 += 1
    r5 = rates.five_star(batch.pity5)
    r4 = rates.four_star(batch.pity4)
    is5 = x < r5
    is4 = ~is5 & (x < r5 + r4)  # a 5-star takes priority; it does not reset 4-star pity

    five = rules.five(batch, is5, rng, tune)
    four = rules.four(batch, is4, rng, tune)
    batch.pity5[is5] = 0
    batch.pity4[is4] = 0

    batch.n5 += is5
    batch.target5 += five.target
    batch.other5 += five.other
    batch.n4 += is4
    batch.featured4 += four.featured
    batch.third4 += four.third
    batch.offrate_char += four.offrate_char
    batch.offrate_weapon += four.offrate_weapon

    bonus_before = batch.bonus.copy()
    if use_starglitter:
        batch.glitter += five.glitter + four.glitter
        exchanged = batch.glitter // STARGLITTER_PER_FATE
        batch.glitter -= exchanged * STARGLITTER_PER_FATE
        batch.bonus += exchanged
        batch.left += exchanged
    batch.left -= 1
    return five, bonus_before


def run(request: SimRequest, *, use_starglitter: bool = True, seed: int | None = None) -> Outcome:
    rules = get_rules(request.banner)
    tune = make_tuning(rules, request.assumptions, request.state.epitomized_path)
    needed = request.copies_needed
    rng = np.random.default_rng(seed)
    batch = Batch.new(request.trials, request.state, request.fates)
    out = Outcome.empty(request.trials)

    wish = 0
    while batch.size:
        wish += 1
        _, bonus_before = wish_once(batch, rules, tune, rng, use_starglitter)

        done = batch.left <= 0 if needed is None else batch.target5 >= needed
        if wish >= SAFETY_CAP:
            done[:] = True
        if done.any():
            i = batch.ids[done]
            out.pulls[i] = wish
            out.bonus[i] = batch.bonus[done]
            # fates won back on the winning wish itself cannot pay for it
            out.paid[i] = np.maximum(0, wish - bonus_before[done])
            for name in TALLIES:
                out.tallies[name][i] = getattr(batch, name)[done]
        batch = batch.select(~done)
    return out
