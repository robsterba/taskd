"""Tests for authentication modes (legacy anonymous + credential resolution)."""

from app.auth import get_configured_api_key


def _unset_key(monkeypatch):
    monkeypatch.delenv("TASKD_API_KEY", raising=False)


def test_open_when_no_users_and_no_env_key(client, monkeypatch):
    """Legacy anonymous mode: no users + no TASKD_API_KEY = open access."""
    _unset_key(monkeypatch)
    assert client.get("/api/v1/tasks").status_code == 200
    assert client.post("/api/v1/tasks", json={"name": "t"}).status_code == 201


def test_env_key_gates_anonymous_mode(client, monkeypatch):
    """Legacy anonymous mode honors TASKD_API_KEY exactly as before."""
    monkeypatch.setenv("TASKD_API_KEY", "test-secret-123")
    assert client.get("/api/v1/tasks").status_code == 401
    assert (
        client.get("/api/v1/tasks", headers={"X-API-Key": "wrong"}).status_code == 401
    )
    res = client.get("/api/v1/tasks", headers={"X-API-Key": "test-secret-123"})
    assert res.status_code == 200
    assert res.json()["tasks"] == []


def test_health_and_version_bypass_auth(client, monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "test-secret-123")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/version").status_code == 200


def test_write_endpoints_protected_in_gated_mode(client, monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "test-secret-123")
    res = client.post(
        "/api/v1/tasks", json={"name": "sneaky"}, headers={"X-API-Key": "nope"}
    )
    assert res.status_code == 401


def test_me_reports_setup_required(client, monkeypatch):
    """/auth/me always answers 200; setup_required drives the GUI wizard."""
    _unset_key(monkeypatch)
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 200
    body = res.json()
    assert body["setup_required"] is True
    assert body["authenticated"] is False
    assert body["anonymous_admin"] is True
    assert body["user"] is None


def test_me_unauthenticated_when_gated(client, monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "test-secret-123")
    body = client.get("/api/v1/auth/me").json()
    assert body["setup_required"] is True
    assert body["authenticated"] is False
    assert body["anonymous_admin"] is False


def test_constant_time_compare_for_env_key(client, monkeypatch):
    """The env key comparison must use secrets.compare_digest."""
    import secrets

    monkeypatch.setenv("TASKD_API_KEY", "k")
    original = secrets.compare_digest
    called = {}

    def spy(a, b):
        called["yes"] = True
        return original(a, b)

    monkeypatch.setattr(secrets, "compare_digest", spy)
    res = client.get("/api/v1/tasks", headers={"X-API-Key": "k"})
    assert res.status_code == 200
    assert called.get("yes") is True


def test_password_hash_roundtrip():
    from app.auth import hash_password, verify_password

    stored = hash_password("correct horse battery staple")
    assert stored.startswith("pbkdf2_sha256$")
    assert "correct horse battery staple" not in stored
    assert verify_password("correct horse battery staple", stored) is True
    assert verify_password("wrong password", stored) is False
    assert verify_password("x", "not-a-valid-hash") is False
    # Unique salts: same password hashes differently twice
    assert stored != hash_password("correct horse battery staple")


def test_get_configured_api_key(monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "")
    assert get_configured_api_key() is None
    monkeypatch.setenv("TASKD_API_KEY", "abc")
    assert get_configured_api_key() == "abc"
