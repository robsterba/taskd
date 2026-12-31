"""Authorization tests: per-user isolation across tasks, outcomes, tags,
webhooks, and integrations once multiple users exist.

Every test boots the same scenario: admin "rob" (bootstrap), plus
non-admin users "alice" and "bob", each with their own login session.
"""

import pytest

from app.services import webhook_service


@pytest.fixture(autouse=True)
def _no_env_key(monkeypatch):
    monkeypatch.delenv("TASKD_API_KEY", raising=False)


@pytest.fixture
def users(make_client):
    """Boot the three-user world; return login clients by username."""
    admin = make_client()
    assert (
        admin.post(
            "/api/v1/auth/bootstrap",
            json={"username": "rob", "password": "admin-password"},
        ).status_code
        == 200
    )
    for username in ("alice", "bob"):
        assert (
            admin.post(
                "/api/v1/auth/users",
                json={"username": username, "password": "user-password"},
            ).status_code
            == 201
        )
    clients = {"rob": admin}
    for username in ("alice", "bob"):
        c = make_client()
        res = c.post(
            "/api/v1/auth/login",
            json={"username": username, "password": "user-password"},
        )
        assert res.status_code == 200
        clients[username] = c
    return clients


def _create(users, name, **fields):
    res = users["alice"].post("/api/v1/tasks", json={"name": name, **fields})
    assert res.status_code == 201, res.text
    return res.json()


def _import(users, client_name, name, **plan):
    payload = {"name": name, "tasks": [{"name": f"{name} step", "due": "2026-06-01"}]}
    payload.update(plan)
    res = users[client_name].post("/api/v1/outcomes/import", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# Task isolation
# ---------------------------------------------------------------------------


def test_task_lists_are_isolated(users):
    _create(users, "alice private")
    assert (
        users["bob"].post("/api/v1/tasks", json={"name": "bob private"}).status_code
        == 201
    )

    alice_tasks = users["alice"].get("/api/v1/tasks").json()["tasks"]
    bob_tasks = users["bob"].get("/api/v1/tasks").json()["tasks"]
    assert [t["name"] for t in alice_tasks] == ["alice private"]
    assert [t["name"] for t in bob_tasks] == ["bob private"]


def test_task_get_update_complete_delete_return_404_for_others(users):
    task = _create(users, "alice secret")

    assert users["bob"].get(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert (
        users["bob"]
        .patch(f"/api/v1/tasks/{task['id']}", json={"name": "hijacked"})
        .status_code
        == 404
    )
    assert users["bob"].post(f"/api/v1/tasks/{task['id']}/complete").status_code == 404
    assert users["bob"].delete(f"/api/v1/tasks/{task['id']}").status_code == 404

    # Alice still sees it intact
    detail = users["alice"].get(f"/api/v1/tasks/{task['id']}").json()
    assert detail["name"] == "alice secret"
    assert detail["status"] == "todo"


def test_cross_user_subtask_parenting_rejected(users):
    parent = _create(users, "alice parent")
    res = users["bob"].post(
        "/api/v1/tasks",
        json={"name": "bob child", "parent_task_id": parent["id"]},
    )
    assert res.status_code == 422
    assert "not found" in res.json()["detail"]


def test_cross_user_subtask_move_rejected(users):
    parent = _create(users, "alice parent")
    bob_task = users["bob"].post("/api/v1/tasks", json={"name": "bob task"}).json()
    res = users["bob"].patch(
        f"/api/v1/tasks/{bob_task['id']}", json={"parent_task_id": parent["id"]}
    )
    assert res.status_code == 422


def test_cross_user_outcome_attach_rejected(users):
    outcome = _import(users, "alice", "Alice outcome")["outcome_id"]
    bob_task = users["bob"].post("/api/v1/tasks", json={"name": "bob task"}).json()
    res = users["bob"].patch(
        f"/api/v1/tasks/{bob_task['id']}", json={"outcome_id": outcome}
    )
    assert res.status_code == 422


def test_changed_tasks_and_sources_are_scoped(users):
    _create(users, "alice task", source="integration-x")
    users["bob"].post(
        "/api/v1/tasks", json={"name": "bob task", "source": "integration-y"}
    )

    alice_sources = users["alice"].get("/api/v1/tasks/sources").json()["sources"]
    bob_sources = users["bob"].get("/api/v1/tasks/sources").json()["sources"]
    assert alice_sources == ["integration-x"]
    assert bob_sources == ["integration-y"]

    alice_changed = (
        users["alice"].get("/api/v1/tasks/changed?since=2020-01-01T00:00:00Z").json()
    )
    assert [t["name"] for t in alice_changed["tasks"]] == ["alice task"]


def test_recurrence_spawn_inherits_owner(users):
    task = _create(
        users, "alice daily", recurrence={"interval": "daily", "interval_count": 1}
    )
    assert (
        users["alice"].post(f"/api/v1/tasks/{task['id']}/complete").status_code == 200
    )

    bob_names = [t["name"] for t in users["bob"].get("/api/v1/tasks").json()["tasks"]]
    assert bob_names == []

    alice_tasks = users["alice"].get("/api/v1/tasks").json()["tasks"]
    spawned = [t for t in alice_tasks if t["status"] == "todo"]
    assert len(spawned) == 1
    assert spawned[0]["name"] == "alice daily"


# ---------------------------------------------------------------------------
# Outcome isolation
# ---------------------------------------------------------------------------


def test_outcomes_are_isolated(users):
    outcome_id = _import(users, "alice", "Alice outcome")["outcome_id"]

    assert users["bob"].get("/api/v1/outcomes").json()["outcomes"] == []
    assert users["bob"].get(f"/api/v1/outcomes/{outcome_id}").status_code == 404
    assert (
        users["bob"]
        .patch(f"/api/v1/outcomes/{outcome_id}", json={"status": "paused"})
        .status_code
        == 404
    )
    assert users["bob"].delete(f"/api/v1/outcomes/{outcome_id}").status_code == 404

    detail = users["alice"].get(f"/api/v1/outcomes/{outcome_id}").json()
    assert detail["name"] == "Alice outcome"
    assert detail["progress"]["total"] == 1


def test_outcome_import_tasks_are_scoped(users):
    outcome_id = _import(users, "alice", "Alice outcome")["outcome_id"]
    alice_tasks = users["alice"].get("/api/v1/tasks").json()["tasks"]
    assert len(alice_tasks) == 1
    assert alice_tasks[0]["outcome_id"] == outcome_id
    assert users["bob"].get("/api/v1/tasks").json()["tasks"] == []


def test_same_outcome_name_allowed_for_different_users(users):
    _import(users, "alice", "Spanish fluency")
    res = users["bob"].post(
        "/api/v1/outcomes/import",
        json={
            "name": "Spanish fluency",
            "tasks": [{"name": "bob spanish step", "due": "2026-06-01"}],
        },
    )
    assert res.status_code == 201
    # But not twice for the same user
    res2 = users["alice"].post(
        "/api/v1/outcomes/import",
        json={
            "name": "Spanish fluency",
            "tasks": [{"name": "alice again", "due": "2026-06-01"}],
        },
    )
    assert res2.status_code == 422


# ---------------------------------------------------------------------------
# Tags: shared namespace, per-user counts, admin-only mutations
# ---------------------------------------------------------------------------


def test_tags_shared_with_per_user_counts(users):
    _create(users, "alice task", tags=["spanish"])
    users["bob"].post(
        "/api/v1/tasks", json={"name": "bob task", "tags": ["spanish", "extra"]}
    ).json()

    alice_tags = {
        t["name"]: t["task_count"] for t in users["alice"].get("/api/v1/tags").json()
    }
    bob_tags = {
        t["name"]: t["task_count"] for t in users["bob"].get("/api/v1/tags").json()
    }
    # Shared namespace: both see both tags
    assert set(alice_tags) == {"spanish", "extra"}
    assert set(bob_tags) == {"spanish", "extra"}
    # But counts are per-user
    assert alice_tags["spanish"] == 1 and alice_tags["extra"] == 0
    assert bob_tags["spanish"] == 1 and bob_tags["extra"] == 1


def test_tag_rename_and_delete_admin_only(users):
    _create(users, "alice task", tags=["spanish"])

    res = users["alice"].patch("/api/v1/tags/spanish", json={"name": "espanol"})
    assert res.status_code == 403
    assert users["alice"].delete("/api/v1/tags/spanish").status_code == 403

    admin_res = users["rob"].patch("/api/v1/tags/spanish", json={"name": "espanol"})
    assert admin_res.status_code == 200
    assert users["rob"].delete("/api/v1/tags/espanol").status_code == 204


# ---------------------------------------------------------------------------
# Webhooks: admin-only, and dispatch only fires for the owner's tasks
# ---------------------------------------------------------------------------


@pytest.fixture
def capture_sends(monkeypatch):
    captured = []

    def fake_send(url, secret, body):
        captured.append((url, body))
        return 200

    monkeypatch.setattr(webhook_service, "_send_webhook", fake_send)
    return captured


def test_webhook_endpoints_admin_only(users):
    assert users["alice"].get("/api/v1/webhooks").status_code == 403
    assert (
        users["alice"]
        .post(
            "/api/v1/webhooks",
            json={"url": "http://x.example/h", "events": ["task.created"]},
        )
        .status_code
        == 403
    )

    res = users["rob"].post(
        "/api/v1/webhooks",
        json={"url": "http://x.example/h", "events": ["task.created"]},
    )
    assert res.status_code == 201
    webhook_id = res.json()["id"]
    assert users["alice"].delete(f"/api/v1/webhooks/{webhook_id}").status_code == 403


def test_webhooks_only_receive_owner_events(users, capture_sends):
    res = users["rob"].post(
        "/api/v1/webhooks",
        json={"url": "http://admin.example/h", "events": ["task.created"]},
    )
    assert res.status_code == 201

    # Alice's task creation must NOT reach the admin's webhook
    _create(users, "alice task")
    webhook_service.drain_queue()
    assert capture_sends == []

    # The admin's own task creation must
    users["rob"].post("/api/v1/tasks", json={"name": "rob task"})
    webhook_service.drain_queue()
    assert len(capture_sends) == 1
    body = capture_sends[0][1]
    assert b"rob task" in body


# ---------------------------------------------------------------------------
# Anonymous mode vanishes once users exist
# ---------------------------------------------------------------------------


def test_unauthenticated_requests_rejected_after_bootstrap(make_client):
    admin = make_client()
    admin.post(
        "/api/v1/auth/bootstrap",
        json={"username": "rob", "password": "admin-password"},
    )
    stranger = make_client()
    assert stranger.get("/api/v1/tasks").status_code == 401
    assert stranger.get("/api/v1/outcomes").status_code == 401
    assert stranger.get("/api/v1/tags").status_code == 401
    assert stranger.get("/api/v1/webhooks").status_code == 401
    # Health stays open for container healthchecks
    assert stranger.get("/api/v1/health").status_code == 200
