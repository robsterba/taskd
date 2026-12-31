"""Recurrence logic for tasks."""

from datetime import datetime, date, timezone, timedelta
from dateutil.relativedelta import relativedelta
from typing import Optional, Dict, Any


def _interval_delta(recurrence: Dict[str, Any]):
    """Timedelta/relativedelta for one interval step of a recurrence rule.

    Unknown intervals fall back to daily, matching the historical
    behavior of this engine.
    """
    interval = recurrence.get("interval", "daily") or "daily"
    count = recurrence.get("interval_count", 1) or 1
    if interval == "weekly":
        return timedelta(weeks=count)
    if interval == "monthly":
        return relativedelta(months=count)
    if interval == "yearly":
        return relativedelta(years=count)
    return timedelta(days=count)


def _coerce_utc(dt: datetime) -> datetime:
    if not dt.tzinfo:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _parse_until(until) -> Optional[date]:
    """Parse the recurrence rule's optional 'until' bound (ISO date)."""
    if until is None:
        return None
    if isinstance(until, datetime):
        return until.date()
    if isinstance(until, date):
        return until
    if isinstance(until, str):
        try:
            return date.fromisoformat(until)
        except ValueError:
            return None
    return None


def compute_next_due_date(
    current_due_date: Optional[datetime],
    recurrence: Dict[str, Any],
    now: Optional[datetime] = None,
) -> Optional[datetime]:
    """
    Compute the next occurrence's due date for a completed recurring task.

    The next occurrence is anchored to the previous due date and advanced
    in whole interval steps until it falls on a future calendar day, so
    missed occurrences are skipped and the schedule anchor (weekday,
    day-of-month) is preserved. A task with no due date anchors at the
    completion time.

    A recurrence rule with an 'until' bound (ISO date string) ends the
    chain once the next occurrence would fall past that date: returns
    None and no new occurrence is spawned.

    Args:
        current_due_date: The completed task's due date (may be None)
        recurrence: Rule dict with 'interval', 'interval_count',
            optional 'until'
        now: Reference time for roll-forward (defaults to current UTC)

    Returns:
        The next due date, or None if the chain has ended
    """
    if not recurrence:
        return None

    now = _coerce_utc(now or datetime.now(timezone.utc))
    delta = _interval_delta(recurrence)

    if current_due_date:
        next_due = _coerce_utc(current_due_date) + delta
        # Roll forward in whole intervals so the next occurrence lands on
        # a future calendar day. Missing days are skipped, not made up.
        while next_due.date() <= now.date():
            next_due = next_due + delta
    else:
        # No due date to anchor on: the completion time is the anchor
        next_due = now + delta

    until_date = _parse_until(recurrence.get("until"))
    if until_date is not None and next_due.date() > until_date:
        return None

    return next_due


def should_spawn_next_occurrence(task) -> bool:
    """
    Determine if a new occurrence should be spawned when a task is completed.

    Spawn if:
    - Task has a recurrence rule
    - Task is not archived

    Whether the chain has ended (next occurrence past the rule's 'until'
    bound) is decided by compute_next_due_date, not here.

    Args:
        task: The task model instance

    Returns:
        True if a new occurrence should be spawned
    """
    return task.recurrence is not None and task.status != "archived"
