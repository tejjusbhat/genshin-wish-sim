import pytest
from fastapi.testclient import TestClient

from api import keys
from api.main import create_app
from api.security import SecurityConfig, hash_key, parse_keys

KEY = "wsk_test-key-for-ossicor"
BODY = {"banner": "character", "resources": {"intertwined_fates": 20}, "advanced": {"trials": 1_000, "seed": 1}}


@pytest.fixture
def client():
    cfg = SecurityConfig(keys={hash_key(KEY): "ossicor"}, rate_per_min=3)
    return TestClient(create_app(cfg))


def test_health_is_public_everything_else_needs_the_key(client):
    assert client.get("/api/health").status_code == 200
    for method, url in (("get", "/api/meta"), ("get", "/api/recommendations"), ("post", "/api/simulate")):
        r = getattr(client, method)(url, **({"json": BODY} if method == "post" else {}))
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_key_in_either_header(client):
    assert client.post("/api/simulate", json=BODY, headers={"Authorization": f"Bearer {KEY}"}).status_code == 200
    assert client.post("/api/simulate", json=BODY, headers={"X-API-Key": KEY}).status_code == 200
    assert client.post("/api/simulate", json=BODY, headers={"X-API-Key": KEY + "x"}).status_code == 401


def test_rate_limit_per_key(client):
    h = {"X-API-Key": KEY}
    codes = [client.post("/api/simulate", json=BODY, headers=h).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_failed_attempts_are_throttled(client):
    codes = {client.get("/api/meta", headers={"X-API-Key": "guess"}).status_code for _ in range(25)}
    assert codes == {401, 429}


def test_docs_are_off_with_keys_and_on_in_dev(client):
    assert client.get("/api/docs", headers={"X-API-Key": KEY}).status_code == 404
    assert client.get("/api/openapi.json", headers={"X-API-Key": KEY}).status_code == 404
    assert client.get("/redoc").status_code == 404
    assert TestClient(create_app(SecurityConfig())).get("/api/docs").status_code == 200


def test_security_headers_and_static_page(client):
    r = client.get("/")
    assert r.status_code == 200  # the page itself loads; it asks for the key
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"
    assert "strict-transport-security" not in r.headers
    prod = TestClient(create_app(SecurityConfig(keys={hash_key(KEY): "o"}, production=True)))
    assert "max-age" in prod.get("/").headers["strict-transport-security"]


def test_body_size_limit(client):
    r = client.post("/api/simulate", content=b"x" * 20_000,
                    headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_production_needs_keys(monkeypatch):
    monkeypatch.setenv("WISHSIM_ENV", "production")
    monkeypatch.delenv("WISHSIM_API_KEYS", raising=False)
    with pytest.raises(RuntimeError):
        SecurityConfig.from_env()


def test_key_parsing_and_generator(capsys):
    assert parse_keys(f"a:{hash_key('x')}, b:{hash_key('y')}") == {hash_key("x"): "a", hash_key("y"): "b"}
    with pytest.raises(ValueError):
        parse_keys("a:nothex")
    assert keys.main(["new", "ossicor"]) == 0
    out = capsys.readouterr().out
    key = next(line.strip() for line in out.splitlines() if line.strip().startswith("wsk_"))
    assert f"WISHSIM_API_KEYS=ossicor:{hash_key(key)}" in out
