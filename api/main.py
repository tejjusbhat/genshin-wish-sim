"""FastAPI app: JSON API under /api and the static web UI at /."""
from __future__ import annotations

import os
import threading
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from wishsim import Banner, PlanRequest, SimRequest, simulate, simulate_plan
from wishsim.config import PRIMOGEMS_PER_FATE, RATES

from .cache import GoalTable, ResultCache, load_recommendations
from .security import SecurityConfig, SecurityMiddleware
from .schemas import MAX_WISHES, WHALE_MAX_WISHES, PlanIn, SimulateIn

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# Work budget in simulated wishes (trials x wishes per trial x runs). The default fits a
# full whale plan (C6 R5 on two characters, about 2,800 wishes) at about 45,000 trials,
# which takes about 20 s.
MAX_WORK = int(os.getenv("WISHSIM_MAX_WORK", 250_000_000))
MIN_TRIALS = 1_000
MAX_CONCURRENT = int(os.getenv("WISHSIM_MAX_CONCURRENT", 2))
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)

# simulate() runs every request twice: with and without starglitter.
_RUNS_PER_REQUEST = 2
# Starglitter refunds add roughly this many wishes per fate spent (budget mode).
_STARGLITTER_FACTOR = 1.3
# Mean wishes per copy of the target, for sizing a goal-mode request. Finished trials
# leave the batch, so cost follows the mean, not the unlucky tail.
_WISHES_PER_COPY = {Banner.CHARACTER: 120, Banner.WEAPON: 110, Banner.STANDARD: 60}
# Without Epitomized Path a weapon 5-star is the target only about 37.5% of the time.
_WEAPON_NO_PATH_WISHES_PER_COPY = 180


def _work_per_trial(req: SimRequest | PlanRequest) -> float:
    if isinstance(req, PlanRequest):
        wishes = sum(max(0, u.char_goal - u.char_owned) * _WISHES_PER_COPY[Banner.CHARACTER]
                     + max(0, u.weapon_goal - u.weapon_owned) * _WISHES_PER_COPY[Banner.WEAPON]
                     for u in req.units)
    elif req.copies_needed is None:
        wishes = req.fates * _STARGLITTER_FACTOR
    elif req.banner is Banner.WEAPON and not req.state.epitomized_path:
        wishes = req.copies_needed * _WEAPON_NO_PATH_WISHES_PER_COPY
    else:
        wishes = req.copies_needed * _WISHES_PER_COPY[req.banner]
    return max(wishes, 1) * _RUNS_PER_REQUEST


def _fit_to_budget(req: SimRequest | PlanRequest) -> SimRequest | PlanRequest:
    """Lower the trial count so the request fits MAX_WORK; refuse if that drops below MIN_TRIALS."""
    affordable = int(MAX_WORK // _work_per_trial(req))
    if affordable >= req.trials:
        return req
    if affordable < MIN_TRIALS:
        raise HTTPException(422, "That request is too large: lower the wishes or goal.")
    return replace(req, trials=affordable)


def create_app(security: SecurityConfig | None = None) -> FastAPI:
    security = security or SecurityConfig.from_env()
    docs = not security.auth_enabled  # API docs only in open local development
    app = FastAPI(title="Genshin wish simulator", version="1.0.0", redoc_url=None,
                  docs_url="/api/docs" if docs else None, openapi_url="/api/openapi.json" if docs else None)
    app.add_middleware(SecurityMiddleware, config=security)
    if security.allowed_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=security.allowed_hosts)
    app.state.security = security

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/meta")
    def meta() -> dict:
        return {
            "primogems_per_fate": PRIMOGEMS_PER_FATE,
            "max_wishes": MAX_WISHES,
            "whale_max_wishes": WHALE_MAX_WISHES,
            "banners": [
                {"id": b.value, "label": b.label, "fate": b.fate_type.value, "fate_label": b.fate_type.label,
                 "hard_pity_five_star": RATES[b].hard5, "hard_pity_four_star": RATES[b].hard4}
                for b in Banner
            ],
        }

    goal_table = GoalTable()
    results = ResultCache()
    app.state.goal_table, app.state.results = goal_table, results

    def _run(fn, req, trials_requested: int) -> dict:
        req = _fit_to_budget(req)
        if not _slots.acquire(blocking=False):
            raise HTTPException(503, "The simulator is busy, try again in a few seconds.")
        try:
            result = fn(req)
            result["trials_requested"] = trials_requested
            result["trials_reduced"] = req.trials < trials_requested
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            _slots.release()

    def _cached(kind: str, body, compute) -> dict:
        key = results.key(kind, body, MAX_WORK)
        hit = results.get(key)
        if hit is not None:
            return {**hit, "cached": "recent"}
        result = compute()
        results.put(key, result)
        return result

    @app.post("/api/simulate")
    def run_simulation(body: SimulateIn) -> dict:
        precomputed = goal_table.lookup(body)
        if precomputed is not None:
            return precomputed
        return _cached("simulate", body, lambda: _run(simulate, body.to_request(), body.advanced.trials))

    @app.post("/api/plan")
    def run_plan(body: PlanIn) -> dict:
        """Whale mode: one or two characters and their weapons on one budget."""
        return _cached("plan", body, lambda: _run(simulate_plan, body.to_request(), body.advanced.trials))

    @app.get("/api/recommendations")
    def recommendations() -> dict:
        """Typical costs from a fresh and a guaranteed start (precomputed)."""
        data = load_recommendations()
        if data is None:
            raise HTTPException(503, "Not built yet: run python -m wishsim.precompute")
        return data

    @app.get("/api/cache")
    def cache_status() -> dict:
        return {"goal_table": goal_table.status, "goal_table_trials": goal_table.trials}

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
