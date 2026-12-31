"""Service layer for outcome plans and outcomes.

An outcome plan is a YAML (or JSON) document authored by a person or an
AI assistant. Import resolves every plan item against the plan's start
date, creates the outcome and its tasks in one transaction, and rolls
task progress back up into per-outcome summaries.

Habit chains: each habit imports as ONE active task carrying a
recurrence rule; completing it spawns the next occurrence (see
utils/recurrence.py). Completed occurrences stay in the database, so
per-habit completion counts and outcome progress are pure aggregation
over tasks.
"""

import calendar
import json
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import yaml
from dateutil.relativedelta import relativedelta
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..models import Outcome, Task
from ..schemas import (
    DateOffset,
    HabitSummary,
    ImportCounts,
    ImportPreview,
    ImportPreviewTask,
    ImportResult,
    OutcomeDetailResponse,
    OutcomePlan,
    OutcomeProgress,
    OutcomeResponse,
    OutcomeUpdate,
    PlanHabit,
    RecurrenceInterval,
    RecurrenceRule,
    TaskCreate,
    TaskResponse,
    WEEKDAY_NAMES,
)
from .tag_service import get_or_create_tags
from .task_service import create_task, get_task_detail_response
from .webhook_service import dispatch_event

# Tasks created by a plan import carry this source
TASK_SOURCE_OUTCOME = "outcome"
# Milestones are plain tasks; this auto-tag distinguishes them
MILESTONE_TAG = "milestone"

CADENCE_ORDER = {"daily": 0, "weekly": 1, "monthly": 2, "yearly": 3}


class PlanValidationError(ValueError):
    """A plan failed parsing or validation. The message is user-facing."""


def _outcome_owner_filter(user_id: Optional[str]):
    """Outcome ownership criterion (NULL owner = legacy anonymous mode)."""
    return Outcome.user_id.is_(None) if user_id is None else Outcome.user_id == user_id


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _end_of_day(d: date) -> datetime:
    """Plans resolve to whole days; due dates land at end of day UTC."""
    return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=timezone.utc)


def _start_of_day(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Plan parsing and date resolution
# ---------------------------------------------------------------------------


def parse_plan_text(plan_text: str) -> OutcomePlan:
    """Parse and validate a plan document (YAML or JSON)."""
    if not plan_text or not plan_text.strip():
        raise PlanValidationError("Plan is empty")
    try:
        data = yaml.safe_load(plan_text)
    except yaml.YAMLError as exc:
        raise PlanValidationError(f"Plan is not valid YAML: {exc}")
    if not isinstance(data, dict):
        raise PlanValidationError(
            "Plan must be a YAML/JSON object with name, habits, milestones, tasks"
        )
    try:
        return OutcomePlan.model_validate(data)
    except PydanticValidationError as exc:
        raise PlanValidationError(_format_validation_error(exc))


def _format_validation_error(exc: PydanticValidationError) -> str:
    lines = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "plan"
        lines.append(f"  {loc}: {err['msg']}")
    return "Plan is not valid:\n" + "\n".join(lines)


def resolve_plan_date(spec, plan_start: date) -> date:
    """Resolve a PlanDate (absolute date or offset) against the plan start."""
    if isinstance(spec, date):
        return spec
    if isinstance(spec, DateOffset):
        if spec.days is not None:
            return plan_start + timedelta(days=spec.days)
        if spec.weeks is not None:
            return plan_start + timedelta(weeks=spec.weeks)
        if spec.months is not None:
            return plan_start + relativedelta(months=spec.months)
        if spec.years is not None:
            return plan_start + relativedelta(years=spec.years)
    raise PlanValidationError(f"Unsupported date value: {spec!r}")


def _clamp_month_day(year: int, month: int, day: int) -> date:
    """Day-of-month clamped to the month's length (Jan 31 -> Feb 28)."""
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last))


def _add_months(year: int, month: int, count: int) -> Tuple[int, int]:
    total = year * 12 + (month - 1) + count
    return total // 12, total % 12 + 1


def _first_habit_due(habit: PlanHabit, plan_start: date) -> date:
    """First due date from the habit's start (and weekly/monthly anchor)."""
    start = resolve_plan_date(habit.start, plan_start) if habit.start else plan_start
    if habit.cadence in (RecurrenceInterval.daily, RecurrenceInterval.yearly):
        return start
    if habit.cadence == RecurrenceInterval.weekly:
        if habit.day is None:
            return start
        target = WEEKDAY_NAMES.index(str(habit.day).lower())
        return start + timedelta(days=(target - start.weekday()) % 7)
    # monthly: first month whose day-N is on/after the start
    if habit.day is None:
        return start
    day_num = int(habit.day)
    first = _clamp_month_day(start.year, start.month, day_num)
    if first < start:
        y, m = _add_months(start.year, start.month, 1)
        first = _clamp_month_day(y, m, day_num)
    return first


def _step_habit_due(due: date, habit: PlanHabit) -> date:
    """Advance one interval step, preserving the habit's anchor day."""
    every = habit.every
    if habit.cadence == RecurrenceInterval.daily:
        return due + timedelta(days=every)
    if habit.cadence == RecurrenceInterval.weekly:
        return due + timedelta(weeks=every)
    if habit.cadence == RecurrenceInterval.monthly:
        day_num = int(habit.day) if habit.day is not None else due.day
        y, m = _add_months(due.year, due.month, every)
        return _clamp_month_day(y, m, day_num)
    # yearly
    try:
        return due.replace(year=due.year + every)
    except ValueError:  # Feb 29 in a non-leap year
        return due.replace(year=due.year + every, day=28)


def _first_occurrence(habit: PlanHabit, plan_start: date, import_date: date) -> date:
    """First due date, rolled forward for a late import.

    A plan imported partway through starts its habits from today; the
    missed occurrences are skipped, not backfilled.
    """
    due = _first_habit_due(habit, plan_start)
    while due < import_date:
        due = _step_habit_due(due, habit)
    return due


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def _build_task_specs(
    plan: OutcomePlan, import_date: date
) -> Tuple[date, List[dict], List[str]]:
    """Resolve every plan item into a task-creation spec.

    Returns (plan_start, specs, warnings). Skipped habits (their span
    already ended) appear as specs with "skipped": True so the preview
    can show them; they are not created.
    """
    warnings: List[str] = []
    plan_start = (
        resolve_plan_date(plan.start_date, import_date)
        if plan.start_date
        else import_date
    )
    # An outcome is time-bounded: habits without an explicit end are
    # bounded by the plan's target date, so every chain finishes with
    # the plan instead of running forever
    target = (
        resolve_plan_date(plan.target_date, plan_start) if plan.target_date else None
    )

    specs: List[dict] = []

    for habit in plan.habits:
        first_due = _first_occurrence(habit, plan_start, import_date)
        recurrence = {
            "interval": habit.cadence.value,
            "interval_count": habit.every,
        }
        end_date = resolve_plan_date(habit.end, plan_start) if habit.end else target
        if end_date:
            recurrence["until"] = end_date.isoformat()
            if first_due > end_date:
                warnings.append(
                    f"Skipped habit '{habit.name}': its span ends "
                    f"{end_date.isoformat()}, which has already passed"
                )
                specs.append(
                    {
                        "kind": "habit",
                        "skipped": True,
                        "name": habit.name,
                        "due_date": _end_of_day(first_due),
                        "cadence": habit.cadence.value,
                    }
                )
                continue
        specs.append(
            {
                "kind": "habit",
                "name": habit.name,
                "description": habit.description,
                "priority": habit.priority,
                "tags": list(plan.tags) + list(habit.tags),
                "due_date": _end_of_day(first_due),
                "recurrence": recurrence,
            }
        )

    past_due = 0
    for milestone in plan.milestones:
        due = resolve_plan_date(milestone.due, plan_start)
        if due < import_date:
            past_due += 1
        specs.append(
            {
                "kind": "milestone",
                "name": milestone.name,
                "description": milestone.description,
                "priority": milestone.priority,
                "tags": list(plan.tags) + list(milestone.tags) + [MILESTONE_TAG],
                "due_date": _end_of_day(due),
            }
        )

    for task in plan.tasks:
        due = resolve_plan_date(task.due, plan_start)
        if due < import_date:
            past_due += 1
        specs.append(
            {
                "kind": "task",
                "name": task.name,
                "description": task.description,
                "priority": task.priority,
                "tags": list(plan.tags) + list(task.tags),
                "due_date": _end_of_day(due),
            }
        )

    if past_due:
        warnings.append(
            f"{past_due} milestone(s)/task(s) have a due date already in the past"
        )

    if target and target < import_date:
        warnings.append("The plan's target date is already in the past")

    return plan_start, specs, warnings


def _preview_from_specs(
    plan: OutcomePlan, plan_start: date, specs: List[dict], warnings: List[str]
) -> ImportPreview:
    created = [s for s in specs if not s.get("skipped")]
    counts = ImportCounts(
        habits=sum(1 for s in created if s["kind"] == "habit"),
        milestones=sum(1 for s in created if s["kind"] == "milestone"),
        tasks=sum(1 for s in created if s["kind"] == "task"),
        skipped=len(specs) - len(created),
        total=len(created),
    )
    items = [
        ImportPreviewTask(
            name=s["name"],
            kind=s["kind"],
            due_date=s.get("due_date"),
            cadence=s.get("cadence"),
            status="skipped" if s.get("skipped") else None,
        )
        for s in specs
    ]
    target = (
        resolve_plan_date(plan.target_date, plan_start) if plan.target_date else None
    )
    return ImportPreview(
        outcome_name=plan.name,
        start_date=_start_of_day(plan_start),
        target_date=_end_of_day(target) if target else None,
        counts=counts,
        warnings=warnings,
        items=items,
    )


def import_plan(
    db: Session,
    plan_text: str,
    dry_run: bool = False,
    import_date: Optional[date] = None,
    user_id: Optional[str] = None,
) -> object:
    """Import a plan document. Returns ImportPreview (dry run) or ImportResult.

    The outcome and all its tasks are owned by the importing user. A
    user's outcome names are unique; different users may reuse a name.

    Raises PlanValidationError for unparsable/invalid plans and
    duplicate outcome names.
    """
    plan = parse_plan_text(plan_text)
    today = import_date or _utc_now().date()
    plan_start, specs, warnings = _build_task_specs(plan, today)

    if dry_run:
        return _preview_from_specs(plan, plan_start, specs, warnings)

    # Importing the same plan twice would duplicate every task; reject on
    # the outcome name (case-insensitive) within the user's own outcomes
    existing = (
        db.query(Outcome)
        .filter(
            func.lower(Outcome.name) == plan.name.lower(),
            _outcome_owner_filter(user_id),
        )
        .first()
    )
    if existing:
        raise PlanValidationError(
            f"An outcome named '{plan.name}' already exists; "
            "outcome names must be unique"
        )

    created_specs = [s for s in specs if not s.get("skipped")]

    # Pre-create all tags first: tag creation commits, and the import
    # itself must stay one transaction so a failure rolls back cleanly
    all_tags = set()
    for spec in created_specs:
        all_tags.update(spec.get("tags", []))
    if all_tags:
        get_or_create_tags(db, sorted(all_tags))

    target = (
        resolve_plan_date(plan.target_date, plan_start) if plan.target_date else None
    )
    now = _utc_now()
    outcome = Outcome(
        name=plan.name,
        description=plan.description,
        status="active",
        user_id=user_id,
        start_date=_start_of_day(plan_start),
        target_date=_end_of_day(target) if target else None,
        success_criteria=list(plan.success_criteria),
        resources=[r.model_dump() for r in plan.resources],
        created_at=now,
        updated_at=now,
    )
    db.add(outcome)
    # The Python-side id default is applied at flush; the task creations
    # below reference outcome.id
    db.flush()

    created_tasks = []
    try:
        for spec in created_specs:
            task_data = TaskCreate(
                name=spec["name"],
                description=spec.get("description"),
                priority=spec.get("priority") or "medium",
                due_date=spec.get("due_date"),
                tags=spec.get("tags", []),
                recurrence=(
                    RecurrenceRule(**spec["recurrence"])
                    if spec.get("recurrence")
                    else None
                ),
                outcome_id=outcome.id,
                source=TASK_SOURCE_OUTCOME,
            )
            created_tasks.append(
                create_task(
                    db,
                    task_data,
                    source=TASK_SOURCE_OUTCOME,
                    user_id=user_id,
                    _emit_event=False,
                    _commit=False,
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        raise

    # Webhook events fire post-commit, like every other task creation
    for task in created_tasks:
        db.refresh(task)
        dispatch_event(
            db,
            "task.created",
            get_task_detail_response(db, task).model_dump(mode="json"),
            task_id=task.id,
            user_id=user_id,
        )

    counts = ImportCounts(
        habits=sum(1 for s in created_specs if s["kind"] == "habit"),
        milestones=sum(1 for s in created_specs if s["kind"] == "milestone"),
        tasks=sum(1 for s in created_specs if s["kind"] == "task"),
        skipped=len(specs) - len(created_specs),
        total=len(created_specs),
    )
    return ImportResult(outcome_id=outcome.id, counts=counts, warnings=warnings)


# ---------------------------------------------------------------------------
# Outcome queries and rollups
# ---------------------------------------------------------------------------


def _task_response(task: Task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        name=task.name,
        description=task.description,
        status=task.status,
        priority=task.priority,
        due_date=task.due_date,
        parent_task_id=task.parent_task_id,
        recurrence=task.recurrence,
        source=task.source,
        tags=[tag.name for tag in task.tags] if task.tags else [],
        outcome_id=task.outcome_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _canonical_recurrence(rec) -> str:
    return json.dumps(rec, sort_keys=True) if rec else ""


def _outcome_rows(db: Session, outcome_id: str):
    """Group an outcome's tasks into rows for display and progress.

    Habits group into one row per recurrence chain (identified by name +
    rule): the current occurrence if one is open, otherwise the last
    completed one (the chain has ended). Milestones are tagged; the rest
    are one-off tasks.
    """
    tasks = (
        db.query(Task)
        .filter(Task.outcome_id == outcome_id)
        .options(joinedload(Task.tags))
        .all()
    )

    chains: Dict[Tuple[str, str], dict] = {}
    others: List[Task] = []
    for task in tasks:
        if task.recurrence:
            key = (task.name, _canonical_recurrence(task.recurrence))
            chain = chains.setdefault(
                key, {"current": None, "last_done": None, "done": 0, "cadence": ""}
            )
            chain["cadence"] = task.recurrence.get("interval", "daily")
            if task.status == "done":
                chain["done"] += 1
                if (
                    chain["last_done"] is None
                    or task.created_at > chain["last_done"].created_at
                ):
                    chain["last_done"] = task
            elif (
                chain["current"] is None
                or task.created_at > chain["current"].created_at
            ):
                chain["current"] = task
        else:
            others.append(task)

    habit_rows = []
    for chain in chains.values():
        row = chain["current"] or chain["last_done"]
        if row is not None:
            habit_rows.append((row, chain["cadence"], chain["done"]))

    milestones = [
        t
        for t in others
        if any(tag.name.lower() == MILESTONE_TAG for tag in (t.tags or []))
    ]
    milestone_ids = {t.id for t in milestones}
    one_offs = [t for t in others if t.id not in milestone_ids]
    return habit_rows, milestones, one_offs


def _as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC for comparisons."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _progress(habit_rows, milestones, one_offs) -> OutcomeProgress:
    rows = [r[0] for r in habit_rows] + milestones + one_offs
    active = [t for t in rows if t.status != "archived"]
    done = [t for t in active if t.status == "done"]
    now = _utc_now()
    overdue = [
        t
        for t in active
        if t.status != "done" and t.due_date is not None and _as_utc(t.due_date) < now
    ]
    total = len(active)
    percent = round(100 * len(done) / total) if total else 0
    return OutcomeProgress(
        total=total, done=len(done), overdue=len(overdue), percent=percent
    )


def outcome_response(db: Session, outcome: Outcome) -> OutcomeResponse:
    habit_rows, milestones, one_offs = _outcome_rows(db, outcome.id)
    return OutcomeResponse(
        id=outcome.id,
        name=outcome.name,
        description=outcome.description,
        status=outcome.status,
        start_date=outcome.start_date,
        target_date=outcome.target_date,
        success_criteria=outcome.success_criteria or [],
        resources=outcome.resources or [],
        created_at=outcome.created_at,
        updated_at=outcome.updated_at,
        progress=_progress(habit_rows, milestones, one_offs),
    )


_STATUS_ORDER = {"active": 0, "paused": 1, "achieved": 2, "abandoned": 3}


def list_outcomes(db: Session, user_id: Optional[str] = None) -> List[OutcomeResponse]:
    outcomes = db.query(Outcome).filter(_outcome_owner_filter(user_id)).all()
    responses = [outcome_response(db, o) for o in outcomes]
    responses.sort(
        key=lambda r: (
            _STATUS_ORDER.get(r.status, 99),
            r.target_date or _utc_now().replace(year=9999),
            r.name.lower(),
        )
    )
    return responses


def get_outcome_detail(
    db: Session, outcome_id: str, user_id: Optional[str] = None
) -> Optional[OutcomeDetailResponse]:
    outcome = (
        db.query(Outcome)
        .filter(Outcome.id == outcome_id, _outcome_owner_filter(user_id))
        .first()
    )
    if not outcome:
        return None

    habit_rows, milestones, one_offs = _outcome_rows(db, outcome_id)

    habit_rows.sort(key=lambda r: (CADENCE_ORDER.get(r[1], 99), r[0].name.lower()))
    habits = [
        HabitSummary(task=_task_response(row), cadence=cadence, done_count=done_count)
        for row, cadence, done_count in habit_rows
    ]

    milestones.sort(key=lambda t: (t.due_date is None, t.due_date or _utc_now()))
    one_offs.sort(key=lambda t: (t.due_date is None, t.due_date or _utc_now()))

    base = outcome_response(db, outcome)
    return OutcomeDetailResponse(
        **base.model_dump(),
        habits=habits,
        milestones=[_task_response(t) for t in milestones],
        tasks=[_task_response(t) for t in one_offs],
    )


def update_outcome(
    db: Session,
    outcome_id: str,
    update_data: OutcomeUpdate,
    user_id: Optional[str] = None,
) -> Optional[Outcome]:
    outcome = (
        db.query(Outcome)
        .filter(Outcome.id == outcome_id, _outcome_owner_filter(user_id))
        .first()
    )
    if not outcome:
        return None
    if update_data.name is not None:
        outcome.name = update_data.name
    if update_data.description is not None:
        outcome.description = update_data.description
    if update_data.status is not None:
        outcome.status = update_data.status
    if update_data.start_date is not None:
        outcome.start_date = update_data.start_date
    if update_data.target_date is not None:
        outcome.target_date = update_data.target_date
    if update_data.success_criteria is not None:
        outcome.success_criteria = update_data.success_criteria
    outcome.updated_at = _utc_now()
    db.commit()
    db.refresh(outcome)
    return outcome


def delete_outcome(db: Session, outcome_id: str, user_id: Optional[str] = None) -> bool:
    """Delete an outcome owned by the user. Its tasks stay, unlinked."""
    outcome = (
        db.query(Outcome)
        .filter(Outcome.id == outcome_id, _outcome_owner_filter(user_id))
        .first()
    )
    if not outcome:
        return False
    # Unlink first: on databases where the FK is enforced, deleting the
    # row would otherwise null it anyway; doing it explicitly also
    # covers databases migrated before the FK existed
    db.query(Task).filter(
        Task.outcome_id == outcome_id,
        Task.user_id.is_(None) if user_id is None else Task.user_id == user_id,
    ).update({"outcome_id": None})
    db.delete(outcome)
    db.commit()
    return True
