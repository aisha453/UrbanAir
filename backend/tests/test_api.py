from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth as auth_mod
from app import choreograph as choreograph_mod
from app.auth import AuthUser, get_current_user
from app.main import app
from app.providers import _synthetic_hourly_fallback
from app.ratelimit import limiter


@pytest.fixture(autouse=True)
def _reset_limiter():
    limiter.reset()
    yield
    limiter.reset()


def _with_temp_db(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("URBANAIR_DB_PATH", str(tmp_path / "test_urbanair.db"))


def test_health_no_auth_required() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "llm_keys" in body


def test_auth_returns_503_when_firebase_unconfigured(monkeypatch) -> None:
    app.dependency_overrides.clear()
    monkeypatch.setattr(auth_mod.firebase_admin, "_apps", {})
    monkeypatch.delenv("FIREBASE_CREDENTIALS_JSON", raising=False)
    monkeypatch.delenv("FIREBASE_SERVICE_ACCOUNT_PATH", raising=False)
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)

    client = TestClient(app)
    resp = client.get("/api/me/household")
    assert resp.status_code == 503


def test_firebase_credentials_json_initializes_cert(monkeypatch) -> None:
    monkeypatch.setattr(auth_mod.firebase_admin, "_apps", {})
    monkeypatch.setenv(
        "FIREBASE_CREDENTIALS_JSON",
        '{"type":"service_account","project_id":"demo","private_key":"k\\\\nline","client_email":"a@b.iam.gserviceaccount.com"}',
    )
    captured = {}
    monkeypatch.setattr(auth_mod.credentials, "Certificate", lambda d: captured.setdefault("cert", d) or "cert-obj")
    monkeypatch.setattr(auth_mod.firebase_admin, "initialize_app", lambda cred, options=None: captured.setdefault("init", (cred, options)))

    auth_mod._ensure_firebase_app()
    assert captured["cert"]["private_key"] == "k\nline"
    assert captured["init"][0] is captured["cert"]


def test_auth_rejects_missing_or_invalid_bearer_token_and_accepts_valid(monkeypatch, tmp_path: Path) -> None:
    _with_temp_db(monkeypatch, tmp_path)
    app.dependency_overrides.clear()
    monkeypatch.setattr(auth_mod.firebase_admin, "_apps", {"[DEFAULT]": object()})

    def fake_verify(token: str) -> dict:
        if token == "valid-token":
            return {"uid": "fb-user-1", "email": "alice@example.com"}
        raise ValueError("expired token")

    monkeypatch.setattr(auth_mod.fb_auth, "verify_id_token", fake_verify)

    client = TestClient(app)
    assert client.get("/api/me/household").status_code == 401
    assert client.get("/api/me/household", headers={"Authorization": "Bearer bad-token"}).status_code == 401

    ok_resp = client.get("/api/me/household", headers={"Authorization": "Bearer valid-token"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["city"] == "Delhi"


def test_household_choreograph_and_multi_user_isolation(monkeypatch, tmp_path: Path) -> None:
    _with_temp_db(monkeypatch, tmp_path)
    current_uid = {"uid": "user-A", "email": "a@urbanair.local"}
    app.dependency_overrides[get_current_user] = lambda: AuthUser(**current_uid)

    async def fake_air(lat: float, lon: float):
        return _synthetic_hourly_fallback()

    async def fake_llm(messages, json_mode: bool = False):
        return None, "deterministic"

    monkeypatch.setattr(choreograph_mod, "fetch_hourly_air_and_blh", fake_air)
    monkeypatch.setattr(choreograph_mod, "run_llm_chain", fake_llm)

    client = TestClient(app)
    try:
        # 1. User A saves household profile
        put_resp = client.put(
            "/api/me/household",
            json={
                "city": "Delhi",
                "has_car": True,
                "has_n95": True,
                "members": [
                    {"name": "Child", "age_group": "child", "asthma": False, "knee_pain": False, "max_walk_m": 800},
                    {"name": "Grandma", "age_group": "elderly", "asthma": True, "knee_pain": True, "max_walk_m": 250},
                    {"name": "Parent", "age_group": "adult", "asthma": False, "knee_pain": False, "max_walk_m": 1500},
                ],
            },
        )
        assert put_resp.status_code == 200

        # 2. Choreograph uses saved household when use_saved_household=True
        ch_resp = client.post(
            "/api/choreograph",
            json={"prompt": "Morning 8:15 AM 5 km commute"},
        )
        assert ch_resp.status_code == 200
        body = ch_resp.json()
        assert len(body["cards"]) == 3
        assert len(body["hourly_curve"]) == 24
        assert any(m["name"] == "Grandma" for m in body["parsed_constraints"]["members"])

        baseline, low_dose, low_em = body["cards"]
        assert low_dose["total_dose_ug"] < baseline["total_dose_ug"]

        # 3. User A commits chosen routine
        commit_resp = client.post(
            "/api/trips/commit",
            json={
                "routine_id": low_em["id"],
                "title": low_em["title"],
                "baseline_dose_ug": baseline["total_dose_ug"],
                "chosen_dose_ug": low_em["total_dose_ug"],
                "co2_avoided_g": low_em["co2_avoided_g"],
                "pm25_avoided_g": low_em["pm25_avoided_g"],
            },
        )
        assert commit_resp.status_code == 200

        sum_a = client.get("/api/trips/summary").json()
        assert sum_a["trips_count"] == 1
        assert sum_a["total_dose_avoided_ug"] > 0

        # 4. Switch to User B -> isolated household & empty trip summary
        current_uid["uid"] = "user-B"
        current_uid["email"] = "b@urbanair.local"
        assert client.get("/api/me/household").json()["members"] == []
        assert client.get("/api/trips/summary").json()["trips_count"] == 0
    finally:
        app.dependency_overrides.clear()
