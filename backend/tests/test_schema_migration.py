"""Tests for the lightweight startup schema migration."""

from sqlalchemy import create_engine, inspect, text

from app.database import ensure_schema


def _column_names(engine, table):
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_fresh_database_has_outcome_id():
    import app.models  # noqa: F401  (register models on Base)
    from app.database import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    assert "outcome_id" in _column_names(engine, "tasks")
    assert "outcomes" in inspect(engine).get_table_names()


def test_legacy_database_gains_outcome_id():
    # Simulate a pre-outcome database: only the old tasks table shape
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE tasks (
                    id VARCHAR(36) PRIMARY KEY,
                    name VARCHAR(500) NOT NULL,
                    description TEXT,
                    status VARCHAR(20) NOT NULL DEFAULT 'todo',
                    priority VARCHAR(20) NOT NULL DEFAULT 'medium',
                    due_date DATETIME,
                    parent_task_id VARCHAR(36),
                    recurrence JSON,
                    source VARCHAR(50) NOT NULL DEFAULT 'api',
                    created_at DATETIME,
                    updated_at DATETIME
                )
                """
            )
        )
        conn.execute(
            text("INSERT INTO tasks (id, name) VALUES ('legacy-1', 'Old task')")
        )

    ensure_schema(engine)

    assert "outcome_id" in _column_names(engine, "tasks")
    assert "user_id" in _column_names(engine, "tasks")
    # The indexes are created alongside the columns
    indexes = inspect(engine).get_indexes("tasks")
    assert any(ix["name"] == "ix_tasks_outcome_id" for ix in indexes)
    assert any(ix["name"] == "ix_tasks_user_id" for ix in indexes)

    # Existing rows survive with NULL outcome_id / user_id
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT id, name, outcome_id, user_id FROM tasks")
        ).fetchone()
    assert row == ("legacy-1", "Old task", None, None)


def test_legacy_database_gains_outcome_user_columns():
    """A pre-multi-user database with outcomes/webhooks gains user_id."""
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE tasks (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE outcomes (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE webhooks (id VARCHAR(36) PRIMARY KEY)"))

    ensure_schema(engine)

    assert "user_id" in _column_names(engine, "outcomes")
    assert "user_id" in _column_names(engine, "webhooks")


def test_migration_is_idempotent():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE tasks (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE outcomes (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE webhooks (id VARCHAR(36) PRIMARY KEY)"))

    ensure_schema(engine)
    ensure_schema(engine)  # second run must be a no-op
    assert "outcome_id" in _column_names(engine, "tasks")
    assert "user_id" in _column_names(engine, "tasks")
    assert "user_id" in _column_names(engine, "outcomes")
    assert "user_id" in _column_names(engine, "webhooks")
