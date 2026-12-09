from fastapi.testclient import TestClient

from api import main
from api.main import app
from api.schemas import PlanIn, SimulateIn

client = TestClient(app)


def post(**body):
    body.setdefault("advanced", {"trials": 2_000, "seed": 1})
    return client.post("/api/simulate", json=body)


def test_health_and_meta():
    assert client.get("/api/health").json() == {"status": "ok"}
    banners = {b["id"]: b for b in client.get("/api/meta").json()["banners"]}
    assert banners["standard"]["fate_label"] == "Acquaint Fate"
    assert banners["character"]["fate_label"] == "Intertwined Fate"


def test_budget_run_counts_the_right_fates():
    r = post(banner="standard", resources={"acquaint_fates": 20, "intertwined_fates": 999, "primogems": 320})
    assert r.status_code == 200
    assert r.json()["fates_available"] == 22


def test_goal_run():
    r = post(banner="character", goal_copies=1, resources={"primogems": 1600})
    body = r.json()
    assert r.status_code == 200 and body["mode"] == "target"
    assert "primogems_needed" in body["runs"]["with_starglitter"]


def test_rejects_pity_past_the_banner_limit():
    assert post(banner="weapon", pity={"five_star": 80}, resources={"intertwined_fates": 5}).status_code == 422


def test_rejects_empty_request():
    assert post(banner="character").status_code == 422


def test_oversized_work_lowers_trials(monkeypatch):
    monkeypatch.setattr(main, "MAX_WORK", 2_000 * 100 * 1.3 * 2)
    r = post(banner="character", resources={"intertwined_fates": 200}, advanced={"trials": 5_000, "seed": 1})
    body = r.json()
    assert r.status_code == 200
    assert body["trials"] == 1_000 and body["trials_requested"] == 5_000 and body["trials_reduced"]


def test_rejects_work_that_cannot_fit(monkeypatch):
    monkeypatch.setattr(main, "MAX_WORK", 1_000_000)
    assert post(banner="standard", goal_copies=14).status_code == 422


def test_guard_counts_both_runs():
    req = SimulateIn(banner="standard", resources={"acquaint_fates": 500}).to_request()
    assert main._work_per_trial(req) == 500 * 1.3 * 2
    assert main._fit_to_budget(req).trials == 50_000


def test_full_whale_plan_fits_the_guard_with_fewer_trials():
    full = {"char_owned": 0, "char_goal": 7, "weapon_owned": 0, "weapon_goal": 5}
    req = PlanIn(units=[full, full]).to_request()
    assert 40_000 <= main._fit_to_budget(req).trials < 50_000


def test_tabs_have_their_own_wish_caps():
    from api.schemas import MAX_WISHES
    for banner, fate in (("character", "intertwined_fates"), ("weapon", "intertwined_fates"), ("standard", "acquaint_fates")):
        cap = MAX_WISHES[banner]
        assert post(banner=banner, resources={fate: cap}).status_code == 200
        r = post(banner=banner, resources={fate: cap + 1})
        assert r.status_code == 422 and "Whale mode" in r.text
    # the other banner's fates do not count
    assert post(banner="standard", resources={"acquaint_fates": 10, "intertwined_fates": 1_000}).status_code == 200
    assert client.get("/api/meta").json()["max_wishes"] == MAX_WISHES


def test_plan_endpoint():
    r = client.post("/api/plan", json={
        "resources": {"primogems": 160_000},
        "units": [{"char_goal": 2, "weapon_goal": 1}, {"char_goal": 1}],
        "advanced": {"trials": 2_000, "seed": 1}})
    body = r.json()
    assert r.status_code == 200 and body["mode"] == "plan"
    labels = [m["label"] for m in body["runs"]["with_starglitter"]["milestones"]]
    assert labels == ["A C0", "A R1", "B C0", "A C1"]
    reached = body["runs"]["with_starglitter"]["reached"]
    assert reached["outcomes"]["unlucky"] <= reached["outcomes"]["typical"] <= reached["outcomes"]["lucky"]


def test_plan_limits():
    over = {"primogems": (main.WHALE_MAX_WISHES + 1) * 160}
    assert client.post("/api/plan", json={"resources": over}).status_code == 422
    nothing = {"units": [{"char_owned": 7, "char_goal": 7}]}
    assert client.post("/api/plan", json=nothing).status_code == 422
    three = {"units": [{}, {}, {}]}
    assert client.post("/api/plan", json=three).status_code == 422


def test_serves_the_web_ui():
    r = client.get("/")
    assert r.status_code == 200 and "Wish Simulator" in r.text


def test_goal_cannot_pass_c6_or_r5():
    assert post(banner="character", goal_copies=8).status_code == 422
    assert post(banner="weapon", goal_copies=6).status_code == 422
    assert post(banner="weapon", goal_copies=5, collection={"featured_copies": 5}).status_code == 422
    assert post(banner="weapon", goal_copies=5, collection={"featured_copies": 4}).status_code == 200
