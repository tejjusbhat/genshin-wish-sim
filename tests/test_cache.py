import numpy as np

from api.cache import FINGERPRINT, GoalTable, ResultCache, _summary
from api.schemas import SimulateIn
from wishsim.precompute import GRIDS, QUANTILES


def test_summary_from_percentiles():
    pct = np.arange(100, 201, dtype=np.uint16)  # 0th..100th percentile = 100..200 fates
    s = _summary(pct, 150.0, 12.0, fates_in_hand=150)
    assert s["fates_needed"]["p50"] == 150 and s["primogems_needed"]["p90"] == 190 * 160
    assert s["p_within_budget"] == 0.5
    assert s["cdf"]["probability"][-1] == 1.0
    assert _summary(pct, 150.0, 12.0, fates_in_hand=50)["p_within_budget"] == 0.0


def _table(tmp_path, fingerprint=FINGERPRINT):
    arrays = {}
    for b, grid in GRIDS.items():
        arrays[f"{b.value}_pct"] = np.zeros(grid.shape + (2, len(QUANTILES)), np.uint16)
        arrays[f"{b.value}_mean"] = np.zeros(grid.shape + (2,), np.float32)
        arrays[f"{b.value}_bonus"] = np.zeros(grid.shape + (2,), np.float32)
    # character, pity 10, guaranteed, counter 1, owns C0 (1 copy), goal C2 (3 copies)
    arrays["character_pct"][10, 1, 1, 1, 2] = np.arange(200, 301)
    arrays["character_mean"][10, 1, 1, 1, 2] = 250
    path = tmp_path / "goal_cache.npz"
    np.savez(path, fingerprint=fingerprint, trials=50_000, **arrays)
    return GoalTable(path)


def test_goal_table_lookup(tmp_path):
    table = _table(tmp_path)
    body = SimulateIn(banner="character", goal_copies=3, resources={"intertwined_fates": 240},
                      pity={"five_star": 10, "guaranteed_five_star": True, "radiance_counter": 1},
                      collection={"featured_copies": 1})
    r = table.lookup(body)
    assert r["cached"] == "precomputed" and r["copies_needed"] == 2
    assert r["runs"]["with_starglitter"]["fates_needed"]["p50"] == 250
    assert r["runs"]["with_starglitter"]["p_within_budget"] == 0.4
    # not covered: a seed, custom assumptions, 4-star pity, budget mode
    for change in ({"advanced": {"seed": 1}}, {"advanced": {"win_rate_5050": 0.55}},
                   {"pity": {"five_star": 10, "guaranteed_five_star": True, "four_star": 3}}, {"goal_copies": None}):
        assert table.lookup(body.model_copy(update={k: type(getattr(body, k))(**v) if isinstance(v, dict) else v
                                                     for k, v in change.items()})) is None


def test_stale_goal_table_is_ignored(tmp_path):
    assert _table(tmp_path, fingerprint="old").status == "stale"


def test_result_cache_survives_a_restart(tmp_path):
    body = SimulateIn(banner="character", resources={"intertwined_fates": 10})
    cache = ResultCache(tmp_path)
    key = cache.key("simulate", body, 1)
    assert cache.get(key) is None
    cache.put(key, {"answer": 42})
    assert ResultCache(tmp_path).get(key) == {"answer": 42}
    assert cache.key("simulate", body, 2) != key  # the work cap is part of the key
