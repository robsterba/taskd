"""Database configuration and session management."""

import os
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

# Get data directory from environment variable, default to a relative path
# In Docker, DATA_DIR will be set to /data (mounted volume)
# For local development, default to a 'data' directory next to the app
script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.getenv("DATA_DIR", os.path.join(script_dir, "data"))
DB_PATH = os.path.join(DATA_DIR, "tasks.db")

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# SQLite database URL
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

# Create engine
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}, echo=False
)


# Enable foreign key support for SQLite
# This must be done for each connection
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Create a configured Session class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for declarative models
Base = declarative_base()


def get_db():
    """Dependency to get DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema(engine) -> None:
    """Lightweight in-place schema migration on startup.

    create_all only creates missing tables; it never alters existing
    ones. Add columns introduced after the initial schema here so
    existing databases keep working without a migration framework.
    """
    inspector = inspect(engine)
    if "tasks" not in inspector.get_table_names():
        return

    columns = {c["name"] for c in inspector.get_columns("tasks")}
    if "outcome_id" not in columns:
        # SQLite ALTER TABLE cannot add the REFERENCES clause portably
        # for existing rows; task-outcome unlinking is handled at the
        # service level, so a plain indexed column is enough.
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tasks ADD COLUMN outcome_id VARCHAR(36)"))
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_tasks_outcome_id ON tasks (outcome_id)"
                )
            )

    table_names = inspector.get_table_names()

    # Multi-user ownership columns. The users table itself is new and
    # created by create_all; tables missing entirely here were also just
    # created fresh by create_all, so only alter existing ones. Existing
    # rows keep user_id NULL (legacy anonymous mode) until the first
    # account is bootstrapped.
    if "tasks" in table_names and "user_id" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tasks ADD COLUMN user_id VARCHAR(36)"))
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_tasks_user_id ON tasks (user_id)")
            )

    if "outcomes" in table_names:
        outcome_columns = {c["name"] for c in inspector.get_columns("outcomes")}
        if "user_id" not in outcome_columns:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE outcomes ADD COLUMN user_id VARCHAR(36)")
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_outcomes_user_id ON outcomes (user_id)"
                    )
                )

    if "webhooks" in table_names:
        webhook_columns = {c["name"] for c in inspector.get_columns("webhooks")}
        if "user_id" not in webhook_columns:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE webhooks ADD COLUMN user_id VARCHAR(36)")
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_webhooks_user_id ON webhooks (user_id)"
                    )
                )


def init_db():
    """Initialize database tables and run lightweight migrations."""
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
