"""Fast answers: the precomputed goal table first, then a cache of recent results.

The goal table (data/goal_cache.npz, built by `python -m wishsim.precompute`) covers every
5-star start state for "reach a goal" requests at default Advanced settings. Anything else
is cached after it runs once, in memory and on disk, keyed by the request and the model
fingerprint so a model change never serves old numbers.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np

from wishsim.config import PRIMOGEMS_PER_FATE, RATES, Banner
from wishsim.precompute import CACHE_FILE, RECOMMENDATIONS_FILE, model_fingerprint

FINGERPRINT = model_fingerprint()
CACHE_DIR = Path(os.getenv("WISHSIM_CACHE_DIR", Path(__file__).resolve().parent.parent / "cache"))
CACHE_MAX_FILES = int(os.getenv("WISHSIM_CACHE_MAX_FILES", 5_000))
MEMORY_ITEMS = 256
_DEFAULT_WIN, _DEFAULT_RADIANCE = 0.5, 0.10
_PCTS = (5, 10, 25, 50, 75, 90, 95, 99)


def _summary(pct: np.ndarray, mean: float, bonus: float, fates_in_hand: int) -> dict:
    """The same shape as wishsim.analysis.summarize_target, from 0-100th percentiles."""
    fates = {"mean": float(mean), **{f"p{p}": float(pct[p]) for p in _PCTS}}
    values = np.unique(pct)
    last_q = np.searchsorted(pct, values, side="right") - 1  # highest percentile at each value
    within = None
    if fates_in_hand > 0:
        within = max(0, int(np.searchsorted(pct, fates_in_hand, side="right")) - 1) / 100
    return {
        "fates_needed": fates,
        "primogems_needed": {k: v * PRIMOGEMS_PER_FATE for k, v in fates.items()},
        "bonus_wishes": {"mean": float(bonus)},
        "cdf": {"fates": values.tolist(), "probability": (last_q / 100).tolist()},
        "p_within_budget": within,
    }


class GoalTable:
    def __init__(self, path: Path = CACHE_FILE):
        self.arrays: dict[str, np.ndarray] = {}
        self.trials = 0
        self.status = "missing"
        if path.exists():
            with np.load(path) as z:
                if str(z["fingerprint"]) != FINGERPRINT:
                    self.status = "stale"
                    return
                self.trials = int(z["trials"])
                self.arrays = {k: z[k] for k in z.files if k not in ("fingerprint", "trials")}
                self.status = "ready"

    def lookup(self, body) -> dict | None:
        """A finished response for a SimulateIn, or None when the table does not cover it."""
        if self.status != "ready" or body.goal_copies is None or body.advanced.seed is not None:
            return None
        adv, pity, col = body.advanced, body.pity, body.collection
        if adv.trials > self.trials or adv.win_rate_5050 != _DEFAULT_WIN or adv.radiance_chance_at_2 != _DEFAULT_RADIANCE:
            return None
        if pity.four_star or pity.guaranteed_four_star or col.third_banner_four_star_copies:
            return None
        req = body.to_request()
        b, s = req.banner, req.state
        if b is Banner.WEAPON and not s.epitomized_path:
            return None
        if b is Banner.STANDARD and s.featured_copies:
            return None
        aux = {Banner.CHARACTER: s.radiance_counter, Banner.WEAPON: s.fate_point, Banner.STANDARD: 0}[b]
        guar = int(s.guaranteed5) if b is not Banner.STANDARD else 0
        owned = s.featured_copies if b is not Banner.STANDARD else 0
        total = owned + req.copies_needed
        key = (s.pity5, guar, aux, owned, total - 1)
        pct, mean, bonus = (self.arrays[f"{b.value}_{n}"][key] for n in ("pct", "mean", "bonus"))
        if not pct.any():
            return None
        runs = {name: _summary(pct[g], mean[g], bonus[g], req.fates)
                for g, name in enumerate(("with_starglitter", "without_starglitter"))}
        rates = RATES[b]
        return {
            "mode": "target", "banner": b.value, "banner_label": b.label,
            "fate_type": b.fate_type.value, "fate_label": b.fate_type.label,
            "fates_available": req.fates, "primogem_value": req.fates * PRIMOGEMS_PER_FATE,
            "owned_copies": s.featured_copies, "copies_needed": req.copies_needed,
            "max_copies": b.max_copies, "copies_room": req.copies_room,
            "hard_pity": {"five_star": rates.hard5, "four_star": rates.hard4},
            "trials": self.trials, "trials_requested": adv.trials, "trials_reduced": False,
            "runs": runs, "cached": "precomputed",
        }


class ResultCache:
    """Recent results in memory (LRU) and on disk (survives restarts)."""

    def __init__(self, directory: Path = CACHE_DIR, max_files: int = CACHE_MAX_FILES):
        self.dir = directory
        self.max_files = max_files
        self.memory: OrderedDict[str, dict] = OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def key(kind: str, body, max_work: int) -> str:
        raw = json.dumps([kind, FINGERPRINT, max_work, body.model_dump(mode="json")], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> dict | None:
        with self.lock:
            if key in self.memory:
                self.memory.move_to_end(key)
                return self.memory[key]
        path = self.dir / f"{key}.json"
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        self._remember(key, value)
        return value

    def put(self, key: str, value: dict) -> None:
        self._remember(key, value)
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / f"{key}.tmp"
            tmp.write_text(json.dumps(value), encoding="utf-8")
            tmp.replace(self.dir / f"{key}.json")
            self._prune()
        except OSError:
            pass  # the disk cache is an optimisation only

    def _remember(self, key: str, value: dict) -> None:
        with self.lock:
            self.memory[key] = value
            self.memory.move_to_end(key)
            while len(self.memory) > MEMORY_ITEMS:
                self.memory.popitem(last=False)

    def _prune(self) -> None:
        files = list(self.dir.glob("*.json"))
        if len(files) <= self.max_files:
            return
        files.sort(key=lambda p: p.stat().st_mtime)
        for p in files[: len(files) - self.max_files]:
            p.unlink(missing_ok=True)


def load_recommendations(path: Path = RECOMMENDATIONS_FILE) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    data["stale"] = data.get("fingerprint") != FINGERPRINT
    return data
