from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import auth as auth_mod
from app.main import app
from app.ratelimit import limiter


@pytest.fixture(autouse=True)
def _reset_limiter():
    limiter.reset()
    yield
    limiter.reset()


def test_public_rate_limit_configurable(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_PUBLIC_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SEC", "60")
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    limited = client.get("/health")
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_auth_exponential_backoff_and_no_secret_leak(monkeypatch) -> None:
    app.dependency_overrides.clear()
    monkeypatch.setenv("RATE_LIMIT_AUTH_FAIL_FREE", "2")
    monkeypatch.setenv("RATE_LIMIT_AUTH_FAIL_BASE_SEC", "5")
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_PATH", "C:/secret/path/that/must/not/leak.json")
    monkeypatch.setattr(auth_mod.firebase_admin, "_apps", {"[DEFAULT]": object()})
    monkeypatch.setattr(auth_mod.fb_auth, "verify_id_token", lambda token: (_ for _ in ()).throw(ValueError("internal stack secret")))

    client = TestClient(app)
    r1 = client.get("/api/me/household", headers={"Authorization": "Bearer bad-1"})
    r2 = client.get("/api/me/household", headers={"Authorization": "Bearer bad-1"})
    r3 = client.get("/api/me/household", headers={"Authorization": "Bearer bad-1"})

    assert r1.status_code == 401
    assert "secret" not in r1.text.lower()
    assert "leak.json" not in r1.text.lower()
    assert r2.status_code == 401
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers


def test_authenticated_rate_limit(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("URBANAIR_DB_PATH", str(tmp_path / "rl.db"))
    monkeypatch.setenv("RATE_LIMIT_AUTH_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SEC", "60")
    app.dependency_overrides.clear()
    monkeypatch.setattr(auth_mod.firebase_admin, "_apps", {"[DEFAULT]": object()})
    monkeypatch.setattr(auth_mod.fb_auth, "verify_id_token", lambda t: {"uid": "uid-rl", "email": "u@x.io"})

    client = TestClient(app)
    headers = {"Authorization": "Bearer good-token"}
    assert client.get("/api/me/household", headers=headers).status_code == 200
    assert client.get("/api/me/household", headers=headers).status_code == 200
    assert client.get("/api/me/household", headers=headers).status_code == 429


def test_strict_input_validation_rejects_extra_fields_and_bad_values(monkeypatch) -> None:
    app.dependency_overrides[auth_mod.get_current_user] = lambda: auth_mod.AuthUser(uid="u-val")
    client = TestClient(app)
    try:
        # Unexpected extra field rejected (extra="forbid")
        r_extra = client.post("/api/choreograph", json={"prompt": "office 9 am", "admin": True})
        assert r_extra.status_code == 422

        # Control character / null byte rejected
        r_ctrl = client.post("/api/choreograph", json={"prompt": "office\x00drop"})
        assert r_ctrl.status_code == 422

        # Invalid city symbols rejected
        r_city = client.put("/api/me/household", json={"city": "<script>alert(1)</script>", "members": []})
        assert r_city.status_code == 422

        # Out-of-range query param rejected (not silently clamped)
        r_days = client.get("/api/trips/summary?days=999")
        assert r_days.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_unhandled_error_does_not_leak_internals(monkeypatch) -> None:
    from app import main as main_mod

    app.dependency_overrides[auth_mod.get_current_user] = lambda: auth_mod.AuthUser(uid="u-err")
    monkeypatch.setattr(main_mod, "get_household", lambda uid: (_ for _ in ()).throw(RuntimeError("sqlite C:\\internal\\secret.db locked")))
    client = TestClient(app, raise_server_exceptions=False)
    try:
        resp = client.get("/api/me/household")
        assert resp.status_code == 500
        assert resp.json() == {"detail": "Internal server error."}
        assert "secret.db" not in resp.text
        assert "Traceback" not in resp.text
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
    finally:
        app.dependency_overrides.clear()
