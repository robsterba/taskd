"""Tests for recurrence rule computation: roll-forward, bounds, anchors."""

from datetime import datetime, timezone

from app.utils.recurrence import compute_next_due_date


def _dt(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def test_on_time_daily_spawns_next_day():
    next_due = compute_next_due_date(
        _dt("2027-01-05T23:59:59"),
        {"interval": "daily", "interval_count": 1},
        now=_dt("2027-01-05T10:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-01-06"


def test_overdue_daily_rolls_to_next_future_day():
    # Due Jan 5, completed Jan 8: occurrences 6 and 7 are skipped and
    # the next one lands on the next future day
    next_due = compute_next_due_date(
        _dt("2027-01-05T23:59:59"),
        {"interval": "daily", "interval_count": 1},
        now=_dt("2027-01-08T09:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-01-09"


def test_overdue_weekly_preserves_weekday():
    # Due Monday Jan 4, completed Thursday Jan 28: the next occurrence
    # is the next Monday, not 7 days after completion
    next_due = compute_next_due_date(
        _dt("2027-01-04T23:59:59"),
        {"interval": "weekly", "interval_count": 1},
        now=_dt("2027-01-28T12:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-02-01"  # a Monday


def test_overdue_monthly_preserves_day_of_month():
    next_due = compute_next_due_date(
        _dt("2027-01-15T23:59:59"),
        {"interval": "monthly", "interval_count": 1},
        now=_dt("2027-04-20T09:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-05-15"


def test_no_due_date_anchors_at_completion_time():
    next_due = compute_next_due_date(
        None,
        {"interval": "weekly", "interval_count": 1},
        now=_dt("2027-03-10T08:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-03-17"


def test_until_allows_last_bounded_occurrence():
    rule = {"interval": "daily", "interval_count": 1, "until": "2027-02-15"}
    next_due = compute_next_due_date(
        _dt("2027-02-14T23:59:59"), rule, now=_dt("2027-02-14T20:00:00")
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-02-15"


def test_until_ends_chain():
    rule = {"interval": "daily", "interval_count": 1, "until": "2027-02-15"}
    assert (
        compute_next_due_date(
            _dt("2027-02-15T23:59:59"), rule, now=_dt("2027-02-15T20:00:00")
        )
        is None
    )


def test_until_ends_chain_for_overdue_completion():
    # Completing an overdue occurrence past the bound ends the chain
    # instead of spawning something already expired
    rule = {"interval": "weekly", "interval_count": 1, "until": "2027-03-31"}
    assert (
        compute_next_due_date(
            _dt("2027-03-15T23:59:59"), rule, now=_dt("2027-04-10T09:00:00")
        )
        is None
    )


def test_yearly_interval():
    next_due = compute_next_due_date(
        _dt("2027-01-01T23:59:59"),
        {"interval": "yearly", "interval_count": 1},
        now=_dt("2027-01-05T09:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2028-01-01"


def test_unknown_interval_falls_back_to_daily():
    next_due = compute_next_due_date(
        _dt("2027-01-05T23:59:59"),
        {"interval": "fortnightly", "interval_count": 1},
        now=_dt("2027-01-05T10:00:00"),
    )
    assert next_due.strftime("%Y-%m-%d") == "2027-01-06"
