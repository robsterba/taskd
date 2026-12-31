"""Tests for outcome plans: template, import, rollups, and lifecycle."""

from datetime import date

from app.models import Task
from app.outcome_template import OUTCOME_TEMPLATE
from app.services.outcome_service import import_plan


def minimal_plan(name="Read more books"):
    """A small plan with relative dates, valid at any import time."""
    return {
        "name": name,
        "target_date": {"months": 3},
        "tags": ["reading"],
        "success_criteria": ["Finish three books"],
        "resources": [{"name": "Library card", "role": "free books", "cost": "free"}],
        "habits": [
            {"name": "Read 20 minutes", "cadence": "daily"},
            {
                "name": "Library trip",
                "cadence": "monthly",
                "day": 15,
                "end": {"months": 2},
            },
        ],
        "milestones": [{"name": "Finish first book", "due": {"weeks": 4}}],
        "tasks": [{"name": "Pick the first book", "due": {"days": 1}}],
    }


# --- Template ---


def test_template_endpoint_returns_valid_plan(client):
    response = client.get("/api/v1/outcomes/template")
    assert response.status_code == 200
    assert "yaml" in response.headers["content-type"]
    # The served template must itself be a valid plan (dry-run proves it)
    preview = client.post(
        "/api/v1/outcomes/import?dry_run=true", content=OUTCOME_TEMPLATE
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["outcome_name"] == "Become fluent in Spanish"
    assert body["counts"]["habits"] == 19
    assert body["counts"]["milestones"] == 16
    assert body["counts"]["tasks"] == 12
    assert body["counts"]["total"] == 47
    assert body["target_date"].startswith("2027-12-31")
    assert body["start_date"].startswith("2027-01-01")


# --- Dry run and import ---


def test_dry_run_creates_nothing(client):
    response = client.post("/api/v1/outcomes/import?dry_run=true", json=minimal_plan())
    assert response.status_code == 200
    body = response.json()
    assert body["counts"]["habits"] == 2
    assert body["counts"]["milestones"] == 1
    assert body["counts"]["tasks"] == 1
    assert body["counts"]["total"] == 4
    assert len(body["items"]) == 4

    assert client.get("/api/v1/outcomes").json()["outcomes"] == []
    assert client.get("/api/v1/tasks").json()["total"] == 0


def test_import_creates_outcome_and_tasks(client):
    response = client.post("/api/v1/outcomes/import", json=minimal_plan())
    assert response.status_code == 201
    result = response.json()
    assert result["counts"]["total"] == 4
    assert result["warnings"] == []

    outcomes = client.get("/api/v1/outcomes").json()["outcomes"]
    assert len(outcomes) == 1
    outcome = outcomes[0]
    assert outcome["name"] == "Read more books"
    assert outcome["status"] == "active"
    assert outcome["progress"]["total"] == 4
    assert outcome["progress"]["done"] == 0
    assert outcome["success_criteria"] == ["Finish three books"]

    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    assert len(tasks) == 4
    for task in tasks:
        assert task["source"] == "outcome"
        assert task["outcome_id"] == outcome["id"]
        assert "reading" in task["tags"]

    # Daily habit: first occurrence due today (plan starts at import);
    # without an explicit end it is bounded by the plan's target date
    daily = next(t for t in tasks if t["name"] == "Read 20 minutes")
    assert daily["recurrence"]["interval"] == "daily"
    assert daily["recurrence"]["interval_count"] == 1
    assert daily["recurrence"]["until"] is not None

    # Monthly habit: day-of-month anchor and until bound from `end`
    monthly = next(t for t in tasks if t["name"] == "Library trip")
    assert monthly["recurrence"]["interval"] == "monthly"
    assert monthly["recurrence"]["interval_count"] == 1
    assert monthly["recurrence"]["until"] is not None
    assert "15" in monthly["due_date"]

    # Milestones are tagged so the outcome view can group them
    milestone = next(t for t in tasks if t["name"] == "Finish first book")
    assert "milestone" in milestone["tags"]
    one_off = next(t for t in tasks if t["name"] == "Pick the first book")
    assert "milestone" not in one_off["tags"]


def test_import_accepts_yaml_text(client):
    response = client.post(
        "/api/v1/outcomes/import",
        content="name: Yoga year\nhabits:\n  - name: Stretch\n    cadence: daily\n",
        headers={"Content-Type": "text/yaml"},
    )
    assert response.status_code == 201
    assert response.json()["counts"]["habits"] == 1


def test_import_rejects_duplicate_outcome_name(client):
    assert (
        client.post("/api/v1/outcomes/import", json=minimal_plan()).status_code == 201
    )
    response = client.post(
        "/api/v1/outcomes/import", json=minimal_plan(name="read MORE BOOKS")
    )
    assert response.status_code == 422
    assert "already exists" in response.json()["detail"]


def test_import_rejects_invalid_documents(client):
    # Unparsable YAML
    response = client.post("/api/v1/outcomes/import", content="name: [broken")
    assert response.status_code == 422
    assert "not valid YAML" in response.json()["detail"]

    # Valid YAML, invalid plan
    response = client.post("/api/v1/outcomes/import", content="habits: 7")
    assert response.status_code == 422
    assert "Plan is not valid" in response.json()["detail"]

    # Bad habit fields
    plan = minimal_plan()
    plan["habits"][0]["cadence"] = "hourly"
    response = client.post("/api/v1/outcomes/import", json=plan)
    assert response.status_code == 422

    # Weekly habit with a non-weekday day
    plan = minimal_plan()
    plan["habits"] = [{"name": "X", "cadence": "weekly", "day": "someday"}]
    response = client.post("/api/v1/outcomes/import?dry_run=true", json=plan)
    assert response.status_code == 422
    assert "weekday" in response.json()["detail"]

    # Offset with two units at once
    plan = minimal_plan()
    plan["tasks"][0]["due"] = {"days": 1, "weeks": 2}
    response = client.post("/api/v1/outcomes/import?dry_run=true", json=plan)
    assert response.status_code == 422
    assert "exactly one" in response.json()["detail"]


def test_dry_run_warns_about_past_due_dates(client):
    plan = minimal_plan()
    plan["tasks"][0]["due"] = "2020-01-01"
    response = client.post("/api/v1/outcomes/import?dry_run=true", json=plan)
    assert response.status_code == 200
    assert any("past" in w for w in response.json()["warnings"])


def test_dry_run_skips_habits_whose_span_ended(client):
    plan = minimal_plan()
    plan["habits"] = [{"name": "Old habit", "cadence": "daily", "end": "2020-01-01"}]
    response = client.post("/api/v1/outcomes/import?dry_run=true", json=plan)
    assert response.status_code == 200
    body = response.json()
    assert body["counts"]["skipped"] == 1
    assert body["counts"]["total"] == 2  # milestone + task remain
    assert any("Skipped habit" in w for w in body["warnings"])
    assert body["items"][0]["status"] == "skipped"

    # A real import creates only the non-skipped items
    response = client.post("/api/v1/outcomes/import", json=plan)
    assert response.status_code == 201
    assert response.json()["counts"]["total"] == 2


# --- Pilot plan (fixed import date, service level) ---


def test_pilot_plan_import(db_session):
    result = import_plan(db_session, OUTCOME_TEMPLATE, import_date=date(2026, 12, 31))
    assert result.counts.habits == 19
    assert result.counts.milestones == 16
    assert result.counts.tasks == 12
    assert result.counts.total == 47
    assert result.counts.skipped == 0
    assert result.warnings == []

    tasks = db_session.query(Task).all()
    assert len(tasks) == 47

    by_name = {t.name: t for t in tasks}

    # Weekly habit anchors to its weekday (Jan 2 2027 is a Saturday)
    weekend = by_name["Weekend long session - 90 min"]
    assert weekend.due_date.strftime("%Y-%m-%d") == "2027-01-02"
    assert weekend.recurrence["interval"] == "weekly"

    # Quarterly checkpoint: monthly every 3, bounded at year end
    checkpoint = by_name[
        "Quarterly checkpoint - 3-min video, native clip test, DS placement"
    ]
    assert checkpoint.recurrence == {
        "interval": "monthly",
        "interval_count": 3,
        "until": "2027-12-31",
    }
    assert checkpoint.due_date.strftime("%Y-%m-%d") == "2027-03-31"

    # Bounded daily habit carries its until bound
    pimsleur = by_name["Pimsleur Level 1 - one lesson"]
    assert pimsleur.recurrence == {
        "interval": "daily",
        "interval_count": 1,
        "until": "2027-02-15",
    }

    # Biweekly habit (every 2 weeks)
    biweekly = by_name["iTalki lessons - 2 this month with your regular tutor"]
    assert biweekly.recurrence["interval_count"] == 2
    assert biweekly.due_date.strftime("%Y-%m-%d") == "2027-07-02"

    # Relative due date resolves from the plan start (months: 12)
    goal_2028 = by_name["Set the 2028 goal (C1? a trip?)"]
    assert goal_2028.due_date.strftime("%Y-%m-%d") == "2028-01-01"

    # Milestones carry their quarter tags plus the milestone tag
    milestone = by_name["Follow full DS Beginner videos without English"]
    tag_names = {t.name for t in milestone.tags}
    assert tag_names == {"spanish", "q1", "milestone"}

    # All tasks link back to the outcome with the outcome source
    for task in tasks:
        assert task.outcome_id == result.outcome_id
        assert task.source == "outcome"


# --- Detail, progress, lifecycle ---


def test_outcome_detail_groups_habits_milestones_tasks(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]

    detail = client.get(f"/api/v1/outcomes/{outcome['id']}").json()
    assert detail["habits"][0]["cadence"] == "daily"
    assert len(detail["habits"]) == 2
    assert len(detail["milestones"]) == 1
    assert len(detail["tasks"]) == 1
    assert detail["progress"]["total"] == 4

    # Unknown outcome id
    response = client.get("/api/v1/outcomes/does-not-exist")
    assert response.status_code == 404


def test_completing_habit_spawns_next_occurrence_linked_to_outcome(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    habit = next(t for t in tasks if t["name"] == "Read 20 minutes")

    completed = client.post(f"/api/v1/tasks/{habit['id']}/complete").json()
    assert completed["status"] == "done"

    # The spawned occurrence keeps the recurrence rule, the tags, the
    # outcome link, and is due one day later
    spawned = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    next_occ = next(
        t for t in spawned if t["name"] == "Read 20 minutes" and t["id"] != habit["id"]
    )
    assert next_occ["status"] == "todo"
    assert next_occ["outcome_id"] == outcome["id"]
    assert next_occ["recurrence"]["interval"] == "daily"
    assert "reading" in next_occ["tags"]

    # The outcome view now reports one completed habit occurrence and
    # counts the habit as done once
    detail = client.get(f"/api/v1/outcomes/{outcome['id']}").json()
    habit_summary = next(
        h for h in detail["habits"] if h["task"]["name"] == "Read 20 minutes"
    )
    assert habit_summary["done_count"] == 1
    assert habit_summary["task"]["status"] == "todo"  # the current occurrence


def test_habit_chain_ends_at_until(client):
    plan = minimal_plan()
    # A habit ending in 2 days: the first occurrence is due today, the
    # chain can spawn at most one more occurrence
    plan["habits"] = [{"name": "Short sprint", "cadence": "daily", "end": {"days": 1}}]
    client.post("/api/v1/outcomes/import", json=plan)
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    habit = next(t for t in tasks if t["name"] == "Short sprint")

    # First completion: next occurrence (due tomorrow) is within bounds
    client.post(f"/api/v1/tasks/{habit['id']}/complete")
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    second = next(
        t for t in tasks if t["name"] == "Short sprint" and t["id"] != habit["id"]
    )
    assert second["status"] == "todo"

    # Second completion: the next occurrence would fall past the bound;
    # the chain ends and no new task spawns
    client.post(f"/api/v1/tasks/{second['id']}/complete")
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    sprints = [t for t in tasks if t["name"] == "Short sprint"]
    assert len(sprints) == 2
    assert all(t["status"] == "done" for t in sprints)

    # The outcome view shows the ended chain as a done row
    detail = client.get(f"/api/v1/outcomes/{outcome['id']}").json()
    assert detail["habits"][0]["task"]["status"] == "done"
    assert detail["habits"][0]["done_count"] == 2


def test_progress_counts_completions(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]

    one_off = next(t for t in tasks if t["name"] == "Pick the first book")
    milestone = next(t for t in tasks if t["name"] == "Finish first book")
    client.post(f"/api/v1/tasks/{one_off['id']}/complete")
    client.post(f"/api/v1/tasks/{milestone['id']}/complete")

    detail = client.get(f"/api/v1/outcomes/{outcome['id']}").json()
    assert detail["progress"]["done"] == 2
    assert detail["progress"]["total"] == 4
    assert detail["progress"]["percent"] == 50


def test_patch_outcome(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]

    response = client.patch(
        f"/api/v1/outcomes/{outcome['id']}",
        json={"status": "achieved", "description": "Done!"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "achieved"
    assert response.json()["description"] == "Done!"

    # Achieved outcomes sort after active ones
    client.post("/api/v1/outcomes/import", json=minimal_plan(name="Second"))
    listing = client.get("/api/v1/outcomes").json()["outcomes"]
    assert [o["status"] for o in listing] == ["active", "achieved"]


def test_delete_outcome_keeps_tasks_unlinked(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]

    response = client.delete(f"/api/v1/outcomes/{outcome['id']}")
    assert response.status_code == 204

    assert client.get("/api/v1/outcomes").json()["outcomes"] == []
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]
    assert len(tasks) == 4
    for task in tasks:
        assert task["outcome_id"] is None
        assert "reading" in task["tags"]  # tags survive the unlink

    assert client.delete("/api/v1/outcomes/none").status_code == 404


def test_task_detail_includes_outcome_id(client):
    client.post("/api/v1/outcomes/import", json=minimal_plan())
    outcome = client.get("/api/v1/outcomes").json()["outcomes"][0]
    tasks = client.get("/api/v1/tasks", params={"limit": 500}).json()["tasks"]

    detail = client.get(f"/api/v1/tasks/{tasks[0]['id']}").json()
    assert detail["outcome_id"] == outcome["id"]
