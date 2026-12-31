"""Tests for multi-user auth: bootstrap, login, sessions, tokens, user admin."""

import pytest

from app.auth import login_throttle


@pytest.fixture(autouse=True)
def _clear_throttle():
    login_throttle._failures.clear()
    yield
    login_throttle._failures.clear()


@pytest.fixture(autouse=True)
def _no_env_key(monkeypatch):
    monkeypatch.delenv("TASKD_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def _clear_throttle():
    login_throttle._failures.clear()
    yield
    login_throttle._failures.clear()


@pytest.fixture(autouse=True)
def _no_env_key(monkeypatch):
    monkeypatch.delenv("TASKD_API_KEY", raising=False)


BOOTSTRAP = {"username": "rob", "password": "hunter2hunter2"}


def _bootstrap(client, **overrides):
    payload = {**BOOTSTRAP, **overrides}
    return client.post("/api/v1/auth/bootstrap", json=payload)


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------


def test_bootstrap_creates_admin_and_logs_in(client):
    res = _bootstrap(client)
    assert res.status_code == 200
    body = res.json()
    assert body["username"] == "rob"
    assert body["is_admin"] is True
    assert body["is_active"] is True
    assert "password_hash" not in body
    assert "taskd_session" in client.cookies
    # The session cookie authorizes API access
    assert client.get("/api/v1/tasks").status_code == 200
    me = client.get("/api/v1/auth/me").json()
    assert me["authenticated"] is True
    assert me["setup_required"] is False
    assert me["user"]["username"] == "rob"


def test_bootstrap_backfills_existing_data(client, db_session):
    """Tasks/outcomes/webhooks created in anonymous mode become the admin's."""
    task = client.post("/api/v1/tasks", json={"name": "legacy task"}).json()
    outcome = client.post(
        "/api/v1/outcomes/import",
        json={
            "name": "Legacy outcome",
            "tasks": [{"name": "Read chapter 1", "due": "2026-03-01"}],
        },
    ).json()
    assert _bootstrap(client).status_code == 200
    assert client.get("/api/v1/tasks").json()["total"] >= 1

    from app.models import Outcome, Task

    assert db_session.get(Task, task["id"]).user_id is not None
    outcome_row = db_session.query(Outcome).filter_by(id=outcome["outcome_id"]).one()
    assert outcome_row.user_id is not None


def test_bootstrap_rejected_twice(client):
    assert _bootstrap(client).status_code == 200
    assert _bootstrap(client, username="other").status_code == 409


def test_bootstrap_rejects_short_password(client):
    assert _bootstrap(client, password="short").status_code == 422


def test_api_requires_credentials_once_users_exist(make_client):
    admin = make_client()
    _bootstrap(admin)
    stranger = make_client()
    assert stranger.get("/api/v1/tasks").status_code == 401
    assert stranger.post("/api/v1/tasks", json={"name": "x"}).status_code == 401
    assert stranger.get("/api/v1/auth/me").json()["setup_required"] is False


# ---------------------------------------------------------------------------
# Login / logout / sessions
# ---------------------------------------------------------------------------


def test_login_sets_session_cookie(make_client):
    admin = make_client()
    _bootstrap(admin)
    fresh = make_client()
    res = fresh.post(
        "/api/v1/auth/login",
        json={"username": "rob", "password": "hunter2hunter2"},
    )
    assert res.status_code == 200
    assert "taskd_session" in fresh.cookies
    assert fresh.get("/api/v1/tasks").status_code == 200


def test_login_rejects_wrong_password(make_client):
    admin = make_client()
    _bootstrap(admin)
    fresh = make_client()
    res = fresh.post(
        "/api/v1/auth/login", json={"username": "rob", "password": "nope-nope"}
    )
    assert res.status_code == 401
    assert "taskd_session" not in fresh.cookies
    assert fresh.get("/api/v1/tasks").status_code == 401


def test_login_before_bootstrap_rejected(client):
    res = client.post(
        "/api/v1/auth/login", json={"username": "rob", "password": "hunter2hunter2"}
    )
    assert res.status_code == 409


def test_logout_invalidates_session(make_client):
    admin = make_client()
    _bootstrap(admin)
    assert admin.get("/api/v1/tasks").status_code == 200
    assert admin.post("/api/v1/auth/logout").status_code == 200
    assert admin.get("/api/v1/tasks").status_code == 401


def test_login_throttled_after_failures(make_client):
    admin = make_client()
    _bootstrap(admin)
    fresh = make_client()
    for _ in range(5):
        res = fresh.post(
            "/api/v1/auth/login", json={"username": "rob", "password": "bad-bad-bad"}
        )
        assert res.status_code == 401
    # Locked out even with the correct password now
    res = fresh.post(
        "/api/v1/auth/login", json={"username": "rob", "password": "hunter2hunter2"}
    )
    assert res.status_code == 429


# ---------------------------------------------------------------------------
# TASKD_API_KEY compatibility
# ---------------------------------------------------------------------------


def test_env_key_maps_to_admin_after_bootstrap(make_client, monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "legacy-integration-key")
    admin = make_client()
    _bootstrap(admin)
    fresh = make_client()
    res = fresh.get("/api/v1/tasks", headers={"X-API-Key": "legacy-integration-key"})
    assert res.status_code == 200
    me = fresh.get(
        "/api/v1/auth/me", headers={"X-API-Key": "legacy-integration-key"}
    ).json()
    assert me["authenticated"] is True
    assert me["user"]["username"] == "rob"


def test_wrong_env_key_rejected(make_client, monkeypatch):
    monkeypatch.setenv("TASKD_API_KEY", "legacy-integration-key")
    admin = make_client()
    _bootstrap(admin)
    fresh = make_client()
    assert fresh.get("/api/v1/tasks", headers={"X-API-Key": "wrong"}).status_code == 401


# ---------------------------------------------------------------------------
# Personal API tokens
# ---------------------------------------------------------------------------


def test_token_lifecycle(make_client):
    admin = make_client()
    _bootstrap(admin)
    res = admin.post("/api/v1/auth/tokens", json={"name": "home assistant"})
    assert res.status_code == 201
    token = res.json()["token"]
    assert token  # raw token shown once

    listing = admin.get("/api/v1/auth/tokens").json()["tokens"]
    assert len(listing) == 1
    assert listing[0]["name"] == "home assistant"
    assert listing[0]["token"] is None  # never exposed again

    fresh = make_client()
    assert fresh.get("/api/v1/tasks", headers={"X-API-Key": token}).status_code == 200
    me = fresh.get("/api/v1/auth/me", headers={"X-API-Key": token}).json()
    assert me["authenticated"] is True
    assert me["user"]["username"] == "rob"

    # Deletion revokes the token
    assert admin.delete(f"/api/v1/auth/tokens/{listing[0]['id']}").status_code == 204
    assert fresh.get("/api/v1/tasks", headers={"X-API-Key": token}).status_code == 401


def test_tokens_require_authentication(make_client):
    fresh = make_client()
    assert fresh.get("/api/v1/auth/tokens").status_code == 401
    assert fresh.post("/api/v1/auth/tokens", json={"name": "x"}).status_code == 401


# ---------------------------------------------------------------------------
# User management (admin only)
# ---------------------------------------------------------------------------


def _create_user(client, username, **overrides):
    payload = {"username": username, "password": "password123", **overrides}
    return client.post("/api/v1/auth/users", json=payload)


def test_admin_can_create_and_list_users(make_client):
    admin = make_client()
    _bootstrap(admin)
    assert _create_user(admin, "alice").status_code == 201
    assert _create_user(admin, "bob", is_admin=True).status_code == 201
    users = {u["username"]: u for u in admin.get("/api/v1/auth/users").json()["users"]}
    assert set(users) == {"rob", "alice", "bob"}
    assert users["bob"]["is_admin"] is True
    assert users["alice"]["is_admin"] is False


def test_non_admin_cannot_manage_users(make_client):
    admin = make_client()
    _bootstrap(admin)
    _create_user(admin, "alice")
    alice = make_client()
    alice.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "password123"}
    )
    assert alice.get("/api/v1/auth/users").status_code == 403
    assert _create_user(alice, "eve").status_code == 403


def test_admin_can_reset_password(make_client):
    admin = make_client()
    _bootstrap(admin)
    user = _create_user(admin, "alice").json()
    assert (
        admin.patch(
            f"/api/v1/auth/users/{user['id']}", json={"password": "new-new-new"}
        ).status_code
        == 200
    )
    fresh = make_client()
    res = fresh.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "new-new-new"}
    )
    assert res.status_code == 200


def test_self_service_password_change(make_client):
    admin = make_client()
    _bootstrap(admin)
    _create_user(admin, "alice")
    alice = make_client()
    alice.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "password123"}
    )
    # Wrong current password is rejected
    res = alice.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong-wrong", "new_password": "changed-pass"},
    )
    assert res.status_code == 401
    # Correct change works and the new password logs in
    res = alice.post(
        "/api/v1/auth/change-password",
        json={"current_password": "password123", "new_password": "changed-pass"},
    )
    assert res.status_code == 200
    fresh = make_client()
    assert (
        fresh.post(
            "/api/v1/auth/login",
            json={"username": "alice", "password": "changed-pass"},
        ).status_code
        == 200
    )
    # The old session survives the password change (only logout revokes it)
    assert alice.get("/api/v1/tasks").status_code == 200


def test_deactivation_invalidates_sessions(make_client):
    admin = make_client()
    _bootstrap(admin)
    user = _create_user(admin, "alice").json()
    alice = make_client()
    alice.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "password123"}
    )
    assert alice.get("/api/v1/tasks").status_code == 200

    assert (
        admin.patch(
            f"/api/v1/auth/users/{user['id']}", json={"is_active": False}
        ).status_code
        == 200
    )
    assert alice.get("/api/v1/tasks").status_code == 401
    # And the deactivated user cannot log back in
    assert (
        alice.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "password123"}
        ).status_code
        == 403
    )


def test_admin_cannot_demote_self_or_last_admin(make_client):
    admin = make_client()
    _bootstrap(admin)
    me = admin.get("/api/v1/auth/me").json()["user"]
    assert (
        admin.patch(
            f"/api/v1/auth/users/{me['id']}", json={"is_admin": False}
        ).status_code
        == 400
    )
    assert (
        admin.patch(
            f"/api/v1/auth/users/{me['id']}", json={"is_active": False}
        ).status_code
        == 400
    )
    # With a second admin, demotion of self is still refused (lockout
    # guard) but the other admin can be demoted... actually self is
    # always refused; demote the other instead.
    second = _create_user(admin, "bob", is_admin=True).json()
    assert (
        admin.patch(
            f"/api/v1/auth/users/{second['id']}", json={"is_admin": False}
        ).status_code
        == 200
    )


def test_username_uniqueness(make_client):
    admin = make_client()
    _bootstrap(admin)
    assert _create_user(admin, "alice").status_code == 201
    assert _create_user(admin, "alice").status_code == 400
    assert _bootstrap(make_client(), username="rob").status_code == 409
