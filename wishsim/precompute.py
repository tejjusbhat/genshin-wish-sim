"""Precompute goal costs for every 5-star start state, plus the recommendations table.

    python -m wishsim.precompute                 # 50,000 trials, all CPU cores but two
    python -m wishsim.precompute --trials 5000   # quick, lower precision

Grid (default Advanced settings, 4-star pity 0, no 4-star guarantee):

    character  5-star pity 0-89 x guarantee x 50/50s-lost counter 0-3 x owned C0-1..C5
    weapon     5-star pity 0-76 x guarantee x fate point 0-1 x owned 0..R4 (Epitomized Path on)
    standard   5-star pity 0-89

One run per start state records the cost of every later copy, so it answers every goal.
Each cell keeps the 0-100th percentiles of the fates you supply (with and without
starglitter), the mean, and the mean bonus wishes. Output: data/goal_cache.npz and
data/recommendations.json, both stamped with the simulator's code fingerprint so a model
change makes them stale instead of wrong.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from .config import Banner
from .models import PlayerState
from .plan import Milestone, PlanRequest, Unit, run_plan

PACKAGE = Path(__file__).resolve().parent
DATA_DIR = PACKAGE.parent / "data"
CACHE_FILE = DATA_DIR / "goal_cache.npz"
RECOMMENDATIONS_FILE = DATA_DIR / "recommendations.json"
QUANTILES = np.arange(101)


@dataclass(frozen=True)
class Grid:
    pity: int      # 5-star pity values 0..pity-1
    guar: int      # guarantee off / on
    aux: int       # character: 50/50s-lost counter 0-3; weapon: fate point 0-1
    owned: int     # owned copies 0..owned-1 (a start state with room to grow)
    copies: int    # most copies a goal can ask for (C6 = 7, R5 = 5)

    @property
    def shape(self) -> tuple[int, ...]:
        return (self.pity, self.guar, self.aux, self.owned, self.copies)


GRIDS = {
    Banner.CHARACTER: Grid(pity=90, guar=2, aux=4, owned=7, copies=7),
    Banner.WEAPON: Grid(pity=77, guar=2, aux=2, owned=5, copies=5),
    Banner.STANDARD: Grid(pity=90, guar=1, aux=1, owned=1, copies=14),
}


def model_fingerprint() -> str:
    """Hash of the simulator's source, so caches built by other code are ignored."""
    h = hashlib.sha256()
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name in ("precompute.py", "__main__.py", "analysis.py", "__init__.py") and path.parent == PACKAGE:
            continue  # summaries and the CLI do not change the simulated numbers
        h.update(path.relative_to(PACKAGE).as_posix().encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:16]


def start_request(banner: Banner, pity: int, guar: int, aux: int, owned: int, trials: int) -> PlanRequest:
    state = PlayerState(pity5=pity, guaranteed5=bool(guar),
                        radiance_counter=aux if banner is Banner.CHARACTER else 1,
                        fate_point=aux if banner is Banner.WEAPON else 0)
    unit = Unit(char_owned=owned if banner is Banner.CHARACTER else 0, char_goal=0,
                weapon_owned=owned if banner is Banner.WEAPON else 0, weapon_goal=0)
    return PlanRequest(character=state if banner is not Banner.WEAPON else PlayerState(),
                       weapon=state if banner is Banner.WEAPON else PlayerState(),
                       units=[unit], trials=trials)


def _cell(task):
    banner, key, trials, seed = task
    grid = GRIDS[banner]
    pity, guar, aux, owned = key
    req = start_request(banner, pity, guar, aux, owned, trials)
    steps = [Milestone(banner, 0, c) for c in range(owned + 1, grid.copies + 1)]
    pct = np.zeros((len(steps), 2, len(QUANTILES)), np.uint16)
    mean = np.zeros((len(steps), 2), np.float32)
    bonus = np.zeros((len(steps), 2), np.float32)
    for g, use in enumerate((True, False)):
        out = run_plan(req, use_starglitter=use, seed=seed + g, steps=steps)
        pct[:, g] = np.percentile(out.paid, QUANTILES, axis=1, method="inverted_cdf").T
        mean[:, g] = out.paid.mean(axis=1)
        bonus[:, g] = out.bonus_steps.mean(axis=1)
    return banner, key, pct, mean, bonus


def _tasks(trials: int, seed: int):
    tasks = []
    for b, grid in GRIDS.items():
        for idx in np.ndindex(grid.pity, grid.guar, grid.aux, grid.owned):
            n = len(tasks)
            tasks.append((b, tuple(int(i) for i in idx), trials, seed + 2 * n))
    # biggest jobs (most copies to pull) first, for even load across workers
    tasks.sort(key=lambda t: -(GRIDS[t[0]].copies - t[1][3]))
    return tasks


def build_grid(trials: int, workers: int, seed: int) -> dict[str, np.ndarray]:
    arrays = {}
    for b, grid in GRIDS.items():
        arrays[f"{b.value}_pct"] = np.zeros(grid.shape + (2, len(QUANTILES)), np.uint16)
        arrays[f"{b.value}_mean"] = np.zeros(grid.shape + (2,), np.float32)
        arrays[f"{b.value}_bonus"] = np.zeros(grid.shape + (2,), np.float32)
    tasks = _tasks(trials, seed)
    start = time.perf_counter()
    with Pool(workers) as pool:
        for done, (b, key, pct, mean, bonus) in enumerate(pool.imap_unordered(_cell, tasks, chunksize=4), 1):
            owned = key[3]
            k = slice(owned, owned + pct.shape[0])  # copy index = total copies - 1
            arrays[f"{b.value}_pct"][key][k] = pct
            arrays[f"{b.value}_mean"][key][k] = mean
            arrays[f"{b.value}_bonus"][key][k] = bonus
            if done % 200 == 0 or done == len(tasks):
                rate = done / (time.perf_counter() - start)
                print(f"  {done}/{len(tasks)} start states, {rate:.1f}/s, "
                      f"about {(len(tasks) - done) / rate / 60:.0f} min left", flush=True)
    return arrays


def _luck(paid: np.ndarray) -> dict[str, int]:
    q = lambda p: int(np.quantile(paid, p, method="inverted_cdf"))  # noqa: E731
    return {"lucky": q(0.1), "typical": q(0.5), "unlucky": q(0.9), "mean": round(float(paid.mean()), 1)}


def _from_grid(arrays, banner: Banner, key, copies: int) -> dict[str, int]:
    pct = arrays[f"{banner.value}_pct"][key][copies - 1][0]  # with starglitter
    return {"lucky": int(pct[10]), "typical": int(pct[50]), "unlucky": int(pct[90]),
            "mean": round(float(arrays[f"{banner.value}_mean"][key][copies - 1][0]), 1)}


def build_recommendations(arrays, trials: int, seed: int) -> dict:
    """Costs from a fresh start and from a guaranteed start, in fates (x160 for primogems)."""
    rows = []
    for c in range(1, 8):
        rows.append({"group": "Character", "label": f"C{c - 1}",
                     "fresh": _from_grid(arrays, Banner.CHARACTER, (0, 0, 1, 0), c),
                     "guaranteed": _from_grid(arrays, Banner.CHARACTER, (0, 1, 1, 0), c)})
    for r in range(1, 6):
        rows.append({"group": "Weapon", "label": f"R{r}",
                     "fresh": _from_grid(arrays, Banner.WEAPON, (0, 0, 0, 0), r),
                     "guaranteed": _from_grid(arrays, Banner.WEAPON, (0, 0, 1, 0), r)})

    def plan(units, guaranteed: bool, n: int):
        req = PlanRequest(character=PlayerState(guaranteed5=guaranteed),
                          weapon=PlayerState(fate_point=int(guaranteed)), units=units, trials=trials)
        return _luck(run_plan(req, seed=seed + n).paid[-1])

    combos = [("Character + weapon", f"C{c - 1} R{r}", [Unit(0, c, 0, r)])
              for c, r in ((1, 1), (2, 1), (3, 1), (4, 1), (7, 1), (7, 5))]
    combos += [("Two characters", f"Both C{c - 1} R{r}", [Unit(0, c, 0, r), Unit(0, c, 0, r)])
               for c, r in ((1, 1), (3, 1), (7, 5))]
    for n, (group, label, units) in enumerate(combos):
        rows.append({"group": group, "label": label,
                     "fresh": plan(units, False, 2 * n), "guaranteed": plan(units, True, 2 * n + 1)})
    return {"rows": rows, "caps": {
        "character_c2_mean": rows[2]["fresh"]["mean"],
        "weapon_r1_mean": rows[7]["fresh"]["mean"],
    }}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trials", type=int, default=50_000)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--seed", type=int, default=20_261_209)
    a = ap.parse_args()

    fingerprint = model_fingerprint()
    print(f"Precomputing goal costs: {a.trials:,} trials, {a.workers} workers, model {fingerprint}")
    t = time.perf_counter()
    arrays = build_grid(a.trials, a.workers, a.seed)
    DATA_DIR.mkdir(exist_ok=True)
    np.savez_compressed(CACHE_FILE, fingerprint=fingerprint, trials=a.trials, **arrays)
    print(f"Wrote {CACHE_FILE} ({CACHE_FILE.stat().st_size / 1e6:.1f} MB) in {(time.perf_counter() - t) / 60:.1f} min")

    rec = build_recommendations(arrays, a.trials, a.seed)
    rec |= {"fingerprint": fingerprint, "trials": a.trials, "primogems_per_fate": 160,
            "generated": time.strftime("%Y-%m-%d")}
    RECOMMENDATIONS_FILE.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    caps = rec["caps"]
    print(f"Wrote {RECOMMENDATIONS_FILE}")
    print(f"Average cost from a fresh start: C2 {caps['character_c2_mean']} wishes, "
          f"R1 {caps['weapon_r1_mean']} wishes -> caps {math.ceil(caps['character_c2_mean'])} / "
          f"{math.ceil(caps['weapon_r1_mean'])}")


if __name__ == "__main__":
    main()
