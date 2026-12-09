import numpy as np
import pytest

from wishsim import Assumptions, Banner, PlanRequest, PlayerState, Resources, SimRequest, Unit, run, simulate
from wishsim.config import RATES, FateType, PRIMOGEMS_PER_FATE
from wishsim.starglitter import character_copy


def request(banner=Banner.CHARACTER, fates=100, **kw):
    return SimRequest(banner, Resources(intertwined_fates=fates, acquaint_fates=fates), trials=kw.pop("trials", 5_000),
                      seed=kw.pop("seed", 1), **kw)


def test_hard_pity_matches_published_curves():
    assert RATES[Banner.CHARACTER].hard5 == 90 and RATES[Banner.CHARACTER].hard4 == 10
    assert RATES[Banner.WEAPON].hard5 == 77 and RATES[Banner.WEAPON].hard4 == 9


def test_first_soft_pity_pull_adds_one_step():
    r = RATES[Banner.CHARACTER]
    assert r.five_star(np.array([73, 74, 75])).tolist() == pytest.approx([0.006, 0.066, 0.126])
    assert r.four_star(np.array([8, 9, 10])).tolist() == pytest.approx([0.051, 0.561, 1.0])


def test_fate_type_per_banner():
    assert Banner.STANDARD.fate_type is FateType.ACQUAINT
    assert Banner.CHARACTER.fate_type is Banner.WEAPON.fate_type is FateType.INTERTWINED


def test_resources_use_the_right_fate_type():
    res = Resources(primogems=320, intertwined_fates=10, acquaint_fates=3)
    assert res.fates_for(Banner.CHARACTER) == 12
    assert res.fates_for(Banner.STANDARD) == 5


def test_same_seed_same_result():
    a = run(request(), seed=7)
    b = run(request(), seed=7)
    assert np.array_equal(a.tallies["target5"], b.tallies["target5"])


def test_without_starglitter_spends_exactly_the_budget():
    out = run(request(fates=60), use_starglitter=False, seed=2)
    assert (out.pulls == 60).all() and (out.bonus == 0).all()


def test_starglitter_adds_wishes_and_copies():
    kw = dict(fates=100, trials=20_000)
    with_sg = run(request(**kw), use_starglitter=True, seed=3)
    without = run(request(**kw), use_starglitter=False, seed=3)
    assert with_sg.bonus.mean() > 5
    assert with_sg.tallies["target5"].mean() > without.tallies["target5"].mean()


def test_hard_pity_guarantees_a_five_star():
    req = request(fates=1, state=PlayerState(pity5=89))
    out = run(req, use_starglitter=False, seed=4)
    assert (out.tallies["n5"] == 1).all()


def test_guaranteed_character_banner_hit():
    req = request(fates=1, state=PlayerState(pity5=89, guaranteed5=True))
    assert (run(req, use_starglitter=False, seed=5).tallies["target5"] == 1).all()


def test_radiance_counter_three_always_wins():
    req = request(fates=1, state=PlayerState(pity5=89, radiance_counter=3))
    assert (run(req, use_starglitter=False, seed=6).tallies["target5"] == 1).all()


def test_epitomized_path_fate_point_gives_chosen_weapon():
    req = request(Banner.WEAPON, fates=1, state=PlayerState(pity5=76, fate_point=1))
    assert (run(req, use_starglitter=False, seed=8).tallies["target5"] == 1).all()


def test_long_run_consolidated_rates():
    """genshin-wishes reports 1.605% / 13.06% for character, 1.878% / 14.86% for weapon."""
    for banner, five, four in ((Banner.CHARACTER, 1.605, 13.06), (Banner.WEAPON, 1.878, 14.86)):
        out = run(request(banner, fates=1_500, trials=3_000), use_starglitter=False, seed=9)
        assert out.tallies["n5"].mean() / 15 == pytest.approx(five, abs=0.05)
        assert out.tallies["n4"].mean() / 15 == pytest.approx(four, abs=0.15)


def test_long_run_featured_share_matches_a_55_percent_5050():
    """With a 55% 50/50 and a guarantee after each loss, 1 / (2 - 0.55) of 5-stars are featured."""
    out = run(request(fates=3_000, trials=1_500), use_starglitter=False, seed=10)
    t, o = out.tallies["target5"].sum(), out.tallies["other5"].sum()
    assert t / (t + o) == pytest.approx(1 / (2 - 0.55), abs=0.015)


def test_character_copy_starglitter_values():
    owned = np.array([0, 1, 6, 7, 9])
    assert character_copy(owned, 10, 25).tolist() == [0, 10, 10, 25, 25]


def test_goal_mode_reports_cost():
    req = SimRequest(Banner.CHARACTER, Resources(primogems=16_000), goal_copies=2, trials=4_000, seed=11)
    d = simulate(req)
    w, wo = d["runs"]["with_starglitter"], d["runs"]["without_starglitter"]
    assert d["mode"] == "target" and d["copies_needed"] == 2
    assert w["primogems_needed"]["p50"] <= wo["primogems_needed"]["p50"]
    assert 0 < w["p_within_budget"] <= 1


def test_validation_rejects_bad_pity():
    with pytest.raises(ValueError):
        SimRequest(Banner.WEAPON, Resources(intertwined_fates=10), state=PlayerState(pity5=80)).validate()
    with pytest.raises(ValueError):
        SimRequest(Banner.CHARACTER).validate()  # nothing to spend and no goal


def test_primogem_conversion_constant():
    assert PRIMOGEMS_PER_FATE == 160


def test_budget_results_stop_at_c6():
    req = SimRequest(Banner.CHARACTER, Resources(intertwined_fates=1_000),
                     PlayerState(featured_copies=5), trials=2_000, seed=3)  # owns C4
    run_ = simulate(req)["runs"]["with_starglitter"]
    assert len(run_["target"]["pmf"]) <= 3          # 0, 1 or 2 more copies: C4, C5, C6
    assert run_["target"]["p_max"] > 0.9 and run_["excess_copies"]["mean"] > 0


def test_plan_matches_single_banner_goal_mode():
    from wishsim.plan import run_plan
    plan = run_plan(PlanRequest(units=[Unit(0, 1, 0, 0)], trials=3_000), seed=1)
    single = run(SimRequest(Banner.CHARACTER, goal_copies=1, trials=3_000), seed=1)
    assert np.array_equal(plan.paid[-1], single.paid)


def test_plan_order_and_shared_pity():
    req = PlanRequest(units=[Unit(0, 3, 0, 2), Unit(0, 1, 0, 1)])
    assert [m.label for m in req.milestones()] == ["A C0", "A R1", "B C0", "B R1", "A C2", "A R2"]
    # pity carries into the plan: starting at 89 makes the first character cheap
    from wishsim.plan import run_plan
    out = run_plan(PlanRequest(character=PlayerState(pity5=89), units=[Unit(0, 1)], trials=500), seed=3)
    # pity 89: the next wish is a 5-star; a lost 50/50 needs at most 90 more
    assert (out.paid[0] <= 91).all() and np.mean(out.paid[0] == 1) > 0.4


def test_lucky_typical_unlucky_order():
    d = simulate(request(fates=300, trials=3_000))
    o = d["runs"]["with_starglitter"]["outcomes"]
    assert o["unlucky"] <= o["typical"] <= o["lucky"]
