"""Turn raw per-trial outcomes into JSON-friendly summaries."""
from __future__ import annotations

import numpy as np

from .config import PRIMOGEMS_PER_FATE, RATES, Banner
from .engine import Outcome, run
from .models import SimRequest
from .plan import UNIT_NAMES, PlanOutcome, PlanRequest, run_plan


def _percentiles(values: np.ndarray, qs=(5, 10, 25, 50, 75, 90, 95, 99)) -> dict[str, float]:
    return {f"p{q}": float(np.percentile(values, q)) for q in qs}


def _pmf(values: np.ndarray) -> list[float]:
    return (np.bincount(values) / values.size).tolist()


def _histogram(values: np.ndarray) -> dict:
    lo = int(values.min())
    return {"start": lo, "counts": np.bincount(values - lo).tolist()}


def _outcomes(values: np.ndarray) -> dict[str, int]:
    """Lucky = the luckiest 10% do at least this well, unlucky = the unluckiest 10% do at most this."""
    q = lambda p: int(np.quantile(values, p, method="inverted_cdf"))  # noqa: E731
    return {"lucky": q(0.9), "typical": q(0.5), "unlucky": q(0.1)}


def summarize_budget(out: Outcome, room: int | None = None) -> dict:
    """`room` is how many more copies still count (up to C6 / R5); None means no cap."""
    pulled = out.tallies["target5"]
    target = pulled if room is None else np.minimum(pulled, room)
    excess = pulled - target
    pmf = _pmf(target)
    tail = np.cumsum(pmf[::-1])[::-1].tolist()
    t = out.tallies
    return {
        "wishes": {"mean": float(out.pulls.mean()), **_percentiles(out.pulls)},
        "bonus_wishes": {"mean": float(out.bonus.mean()), **_percentiles(out.bonus),
                         "histogram": _histogram(out.bonus)},
        "target": {"mean": float(target.mean()), "pmf": pmf, "at_least": tail,
                   "p_max": None if room is None else float(np.mean(target >= room))},
        "outcomes": _outcomes(target),
        "excess_copies": {"mean": float(excess.mean()), "p_any": float(np.mean(excess > 0))},
        "expected": {
            "five_star": float(t["n5"].mean()),
            "target_five_star": float(pulled.mean()),
            "other_five_star": float(t["other5"].mean()),
            "four_star": float(t["n4"].mean()),
            "featured_four_star": float(t["featured4"].mean()),
            "third_banner_four_star": float(t["third4"].mean()),
            "offrate_four_star_character": float(t["offrate_char"].mean()),
            "offrate_four_star_weapon": float(t["offrate_weapon"].mean()),
        },
    }


def summarize_target(out: Outcome, fates_in_hand: int) -> dict:
    values, counts = np.unique(out.paid, return_counts=True)
    cdf = np.cumsum(counts) / out.paid.size
    fates = {"mean": float(out.paid.mean()), **_percentiles(out.paid)}
    return {
        "fates_needed": fates,
        "primogems_needed": {k: v * PRIMOGEMS_PER_FATE for k, v in fates.items()},
        "wishes_made": {"mean": float(out.pulls.mean()), **_percentiles(out.pulls)},
        "bonus_wishes": {"mean": float(out.bonus.mean())},
        "cdf": {"fates": values.tolist(), "probability": cdf.tolist()},
        "p_within_budget": float(np.mean(out.paid <= fates_in_hand)) if fates_in_hand > 0 else None,
    }


def simulate(request: SimRequest) -> dict:
    """Run the request with and without starglitter and return both summaries."""
    request.validate()
    seed = request.seed
    cap = request.banner.max_copies
    room = request.copies_room
    runs = {}
    for key, use in (("with_starglitter", True), ("without_starglitter", False)):
        out = run(request, use_starglitter=use, seed=None if seed is None else seed + (not use))
        runs[key] = (summarize_budget(out, room) if request.copies_needed is None
                     else summarize_target(out, request.fates))
    rates = RATES[request.banner]
    return {
        "mode": "budget" if request.copies_needed is None else "target",
        "banner": request.banner.value,
        "banner_label": request.banner.label,
        "fate_type": request.banner.fate_type.value,
        "fate_label": request.banner.fate_type.label,
        "fates_available": request.fates,
        "primogem_value": request.fates * PRIMOGEMS_PER_FATE,
        "owned_copies": request.state.featured_copies,
        "copies_needed": request.copies_needed,
        "max_copies": cap,
        "copies_room": room,
        "hard_pity": {"five_star": rates.hard5, "four_star": rates.hard4},
        "trials": request.trials,
        "runs": runs,
    }


def _plan_summary(out: PlanOutcome, fates_in_hand: int) -> dict:
    milestones = []
    for m, paid in zip(out.milestones, out.paid):
        fates = {"mean": float(paid.mean()), **_percentiles(paid)}
        milestones.append({
            "label": m.label, "banner": m.banner.value, "unit": m.unit, "copies": m.copies,
            "fates_needed": fates,
            "primogems_needed": {k: v * PRIMOGEMS_PER_FATE for k, v in fates.items()},
            "p_within_budget": float(np.mean(paid <= fates_in_hand)) if fates_in_hand > 0 else None,
        })
    total = out.paid[-1]
    values, counts = np.unique(total, return_counts=True)
    summary = {
        "milestones": milestones,
        "bonus_wishes": {"mean": float(out.bonus.mean())},
        "cdf": {"fates": values.tolist(), "probability": (np.cumsum(counts) / total.size).tolist()},
        "reached": None,
    }
    if fates_in_hand > 0:
        # milestones reached in order with the fates in hand (paid is cumulative, so a prefix)
        reached = (out.paid <= fates_in_hand).sum(axis=0)
        summary["reached"] = {"pmf": _pmf(reached), "outcomes": _outcomes(reached)}
    return summary


def simulate_plan(request: PlanRequest) -> dict:
    """Whale mode: run the plan with and without starglitter and return both summaries."""
    request.validate()
    seed = request.seed
    runs = {}
    for key, use in (("with_starglitter", True), ("without_starglitter", False)):
        out = run_plan(request, use_starglitter=use, seed=None if seed is None else seed + (not use))
        runs[key] = _plan_summary(out, request.fates)
    return {
        "mode": "plan",
        "banner": "whale",
        "banner_label": "Whale mode",
        "fate_label": Banner.CHARACTER.fate_type.label,
        "fates_available": request.fates,
        "primogem_value": request.fates * PRIMOGEMS_PER_FATE,
        "units": [{"name": UNIT_NAMES[i], "char_owned": u.char_owned, "char_goal": u.char_goal,
                   "weapon_owned": u.weapon_owned, "weapon_goal": u.weapon_goal}
                  for i, u in enumerate(request.units)],
        "trials": request.trials,
        "runs": runs,
    }
