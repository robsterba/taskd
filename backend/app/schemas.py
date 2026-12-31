"""Pydantic schemas for request/response validation."""

from datetime import datetime, date
from typing import Annotated, Optional, List, Union
from enum import Enum
from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_serializer,
    field_validator,
    model_validator,
    BeforeValidator,
)


# Enums matching the database enums
class TaskStatus(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"
    archived = "archived"


class TaskPriority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class RecurrenceInterval(str, Enum):
    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"
    yearly = "yearly"


class OutcomeStatus(str, Enum):
    active = "active"
    achieved = "achieved"
    paused = "paused"
    abandoned = "abandoned"


# Tag schemas
class TagBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")


class TagCreate(TagBase):
    pass


class TagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")


class TagResponse(TagBase):
    id: str
    created_at: datetime
    updated_at: datetime
    task_count: int = 0

    model_config = ConfigDict(from_attributes=True)


# Recurrence schema
class RecurrenceRule(BaseModel):
    interval: RecurrenceInterval = Field(..., description="Recurrence interval type")
    interval_count: int = Field(
        default=1, ge=1, le=365, description="Interval count (e.g., every 2 weeks)"
    )
    until: Optional[str] = Field(
        None,
        description="ISO date the recurrence chain ends on (no further "
        "occurrences spawn once the next one would fall past it)",
    )

    @field_validator("interval_count")
    @classmethod
    def validate_interval_count(cls, v):
        if v < 1:
            raise ValueError("interval_count must be at least 1")
        if v > 365:
            raise ValueError("interval_count must be at most 365")
        return v

    @field_validator("until")
    @classmethod
    def validate_until(cls, v):
        if v is None:
            return v
        if isinstance(v, (datetime, date)):
            return v.date().isoformat() if isinstance(v, datetime) else v.isoformat()
        if isinstance(v, str):
            try:
                date.fromisoformat(v)
            except ValueError:
                raise ValueError(f"until must be an ISO date, got: {v!r}")
            return v
        raise ValueError("until must be an ISO date string")


# Task schemas
class TaskBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=500, description="Task name/title")
    description: Optional[str] = Field(
        None, description="Task description (supports markdown)"
    )
    status: Optional[TaskStatus] = Field(
        default=TaskStatus.todo, description="Task status"
    )
    priority: Optional[TaskPriority] = Field(
        default=TaskPriority.medium, description="Task priority"
    )
    due_date: Optional[datetime] = Field(
        None, description="Due date in ISO 8601 format (UTC)"
    )
    recurrence: Optional[RecurrenceRule] = Field(None, description="Recurrence rule")
    parent_task_id: Optional[str] = Field(
        None, description="Parent task ID for subtasks"
    )
    tags: Optional[List[str]] = Field(
        default_factory=list, description="List of tag names"
    )
    source: Optional[str] = Field(
        default="api", max_length=50, description="Source of task creation"
    )
    outcome_id: Optional[str] = Field(None, description="Outcome this task belongs to")


class TaskCreate(TaskBase):
    subtasks: Optional[List[str]] = Field(
        default_factory=list, description="List of subtask names"
    )


class TaskUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    due_date: Optional[datetime] = None
    recurrence: Optional[RecurrenceRule] = None
    parent_task_id: Optional[str] = None
    tags: Optional[List[str]] = None
    source: Optional[str] = Field(None, max_length=50)
    outcome_id: Optional[str] = None


class TaskResponse(TaskBase):
    id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("due_date", "created_at", "updated_at")
    def serialize_datetime(self, dt):
        """Render datetimes as ISO 8601 with a Z suffix when naive (UTC)."""
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class TaskDetailResponse(TaskResponse):
    subtasks: List["TaskResponse"] = []

    model_config = ConfigDict(from_attributes=True)


# Task list response with pagination
class TaskListResponse(BaseModel):
    tasks: List[TaskResponse]
    total: int
    limit: int
    offset: int


# Change tracking response
class TaskChangeResponse(BaseModel):
    tasks: List[TaskResponse]
    since: datetime


# Distinct task sources (for GUI integration view discovery)
class TaskSourcesResponse(BaseModel):
    sources: List[str]


# Health check response
class HealthResponse(BaseModel):
    status: str
    version: str = "1.0.0"
    timestamp: datetime


# Error responses (FastAPI provides these by default, but we define them for consistency)
class ErrorResponse(BaseModel):
    detail: str


# ---------------------------------------------------------------------------
# Authentication / users / tokens
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=1024)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=1024)
    new_password: str = Field(..., min_length=8, max_length=1024)


class UserCreate(BaseModel):
    username: str = Field(
        ..., min_length=1, max_length=255, pattern=r"^[a-zA-Z0-9_.-]+$"
    )
    password: str = Field(..., min_length=8, max_length=1024)
    display_name: Optional[str] = Field(None, max_length=255)
    is_admin: bool = False


class UserUpdate(BaseModel):
    password: Optional[str] = Field(None, min_length=8, max_length=1024)
    display_name: Optional[str] = Field(None, max_length=255)
    is_admin: Optional[bool] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    id: str
    username: str
    display_name: Optional[str] = None
    is_admin: bool
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at")
    def serialize_datetime(self, dt):
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class UserListResponse(BaseModel):
    users: List[UserResponse]


class CurrentUserResponse(BaseModel):
    """Shape of GET /auth/me: what the GUI needs to route itself."""

    authenticated: bool  # a real user (or env-key admin) is attached
    setup_required: bool  # users table is empty (legacy anonymous mode)
    anonymous_admin: bool  # request is served by the legacy anonymous mode
    user: Optional[UserResponse] = None


class TokenCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class TokenResponse(BaseModel):
    id: str
    name: str
    # Only populated at creation; never exposed again afterwards
    token: Optional[str] = None
    created_at: datetime
    last_used_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at", "last_used_at")
    def serialize_datetime(self, dt):
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class TokenListResponse(BaseModel):
    tokens: List[TokenResponse]


# Webhook schemas
ALLOWED_WEBHOOK_EVENTS = [
    "task.created",
    "task.updated",
    "task.completed",
    "task.deleted",
]


class WebhookCreate(BaseModel):
    url: str = Field(
        ..., min_length=1, max_length=2048, description="Callback URL (http/https)"
    )
    events: List[str] = Field(
        ..., min_length=1, description="Event types to subscribe to"
    )
    secret: Optional[str] = Field(
        None,
        min_length=8,
        max_length=128,
        description="HMAC secret; generated if omitted",
    )
    active: bool = Field(True, description="Whether the webhook is active")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("events")
    @classmethod
    def validate_events(cls, v):
        invalid = [e for e in v if e not in ALLOWED_WEBHOOK_EVENTS]
        if invalid:
            raise ValueError(
                f"Unknown event types: {', '.join(invalid)}. Allowed: {', '.join(ALLOWED_WEBHOOK_EVENTS)}"
            )
        return v


class WebhookUpdate(BaseModel):
    url: Optional[str] = Field(None, min_length=1, max_length=2048)
    events: Optional[List[str]] = Field(None, min_length=1)
    secret: Optional[str] = Field(None, min_length=8, max_length=128)
    active: Optional[bool] = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        if v is not None and not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("events")
    @classmethod
    def validate_events(cls, v):
        if v is not None:
            invalid = [e for e in v if e not in ALLOWED_WEBHOOK_EVENTS]
            if invalid:
                raise ValueError(
                    f"Unknown event types: {', '.join(invalid)}. Allowed: {', '.join(ALLOWED_WEBHOOK_EVENTS)}"
                )
        return v


class WebhookResponse(BaseModel):
    id: str
    url: str
    secret: str
    events: List[str]
    active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WebhookDeliveryResponse(BaseModel):
    id: str
    webhook_id: str
    event_type: str
    task_id: Optional[str] = None
    status: str
    response_code: Optional[int] = None
    attempts: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WebhookListResponse(BaseModel):
    webhooks: List[WebhookResponse]


# ---------------------------------------------------------------------------
# Outcome plans
#
# A plan is a YAML (or JSON) document authored by a person or an AI
# assistant and imported via POST /api/v1/outcomes/import. Dates are
# absolute ISO dates or offsets ({months: 3}) resolved against the
# plan's start_date at import time.
# ---------------------------------------------------------------------------

WEEKDAY_NAMES = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


class DateOffset(BaseModel):
    """Relative date: exactly one of days/weeks/months/years from plan start."""

    days: Optional[int] = Field(None, ge=0)
    weeks: Optional[int] = Field(None, ge=0)
    months: Optional[int] = Field(None, ge=0)
    years: Optional[int] = Field(None, ge=0)

    @model_validator(mode="after")
    def exactly_one(self):
        set_fields = [
            f
            for f in ("days", "weeks", "months", "years")
            if getattr(self, f) is not None
        ]
        if len(set_fields) != 1:
            raise ValueError(
                "date offset must set exactly one of days, weeks, months, years"
            )
        return self


def _coerce_plan_date(v):
    """Normalize plan-date input (str/datetime/date/dict) for the union type."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, str):
        try:
            return date.fromisoformat(v)
        except ValueError:
            raise ValueError(f"invalid date (expected YYYY-MM-DD): {v!r}")
    return v


PlanDate = Annotated[Union[date, DateOffset], BeforeValidator(_coerce_plan_date)]


class PlanResource(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    role: Optional[str] = None
    cost: Optional[str] = None


class PlanItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    priority: Optional[TaskPriority] = None
    tags: List[str] = Field(default_factory=list)


class PlanHabit(PlanItem):
    cadence: RecurrenceInterval
    every: int = Field(default=1, ge=1, le=365)
    day: Optional[Union[str, int]] = Field(
        None, description="Weekday for weekly habits, day-of-month for monthly"
    )
    start: Optional[PlanDate] = None
    end: Optional[PlanDate] = None

    @model_validator(mode="after")
    def validate_day(self):
        if self.day is None:
            return self
        if self.cadence == RecurrenceInterval.weekly:
            if str(self.day).lower() not in WEEKDAY_NAMES:
                raise ValueError(
                    f"weekly habit 'day' must be a weekday name, got: {self.day!r}"
                )
        elif self.cadence == RecurrenceInterval.monthly:
            try:
                day_num = int(self.day)
            except (TypeError, ValueError):
                raise ValueError(
                    f"monthly habit 'day' must be a day of month (1-31), got: {self.day!r}"
                )
            if not 1 <= day_num <= 31:
                raise ValueError(f"monthly habit 'day' must be 1-31, got: {day_num}")
        else:
            raise ValueError("'day' only applies to weekly and monthly habits")
        return self


class PlanMilestone(PlanItem):
    due: PlanDate


class PlanTask(PlanItem):
    due: PlanDate


class OutcomePlan(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    start_date: Optional[PlanDate] = None
    target_date: Optional[PlanDate] = None
    tags: List[str] = Field(default_factory=list)
    resources: List[PlanResource] = Field(default_factory=list)
    success_criteria: List[str] = Field(default_factory=list)
    habits: List[PlanHabit] = Field(default_factory=list)
    milestones: List[PlanMilestone] = Field(default_factory=list)
    tasks: List[PlanTask] = Field(default_factory=list)


# Outcome responses
class OutcomeBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    status: OutcomeStatus = OutcomeStatus.active
    start_date: Optional[datetime] = None
    target_date: Optional[datetime] = None
    success_criteria: List[str] = Field(default_factory=list)
    resources: List[PlanResource] = Field(default_factory=list)


class OutcomeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    status: Optional[OutcomeStatus] = None
    start_date: Optional[datetime] = None
    target_date: Optional[datetime] = None
    success_criteria: Optional[List[str]] = None


class OutcomeProgress(BaseModel):
    total: int
    done: int
    overdue: int
    percent: int


class OutcomeResponse(OutcomeBase):
    id: str
    created_at: datetime
    updated_at: datetime
    progress: OutcomeProgress

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("start_date", "target_date", "created_at", "updated_at")
    def serialize_datetime(self, dt):
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class HabitSummary(BaseModel):
    task: TaskResponse
    cadence: str
    done_count: int


class OutcomeDetailResponse(OutcomeResponse):
    habits: List[HabitSummary] = Field(default_factory=list)
    milestones: List[TaskResponse] = Field(default_factory=list)
    tasks: List[TaskResponse] = Field(default_factory=list)


class OutcomeListResponse(BaseModel):
    outcomes: List[OutcomeResponse]


# Import preview / result
class ImportPreviewTask(BaseModel):
    name: str
    kind: str  # habit | milestone | task
    due_date: Optional[datetime] = None
    cadence: Optional[str] = None
    status: Optional[str] = None  # "skipped" for habits whose span has ended

    @field_serializer("due_date")
    def serialize_datetime(self, dt):
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class ImportCounts(BaseModel):
    habits: int
    milestones: int
    tasks: int
    skipped: int
    total: int


class ImportPreview(BaseModel):
    outcome_name: str
    start_date: Optional[datetime] = None
    target_date: Optional[datetime] = None
    counts: ImportCounts
    warnings: List[str] = Field(default_factory=list)
    items: List[ImportPreviewTask] = Field(default_factory=list)

    @field_serializer("start_date", "target_date")
    def serialize_datetime(self, dt):
        if dt is None:
            return None
        return dt.isoformat() + "Z" if dt.tzinfo is None else dt.isoformat()


class ImportResult(BaseModel):
    outcome_id: str
    counts: ImportCounts
    warnings: List[str] = Field(default_factory=list)
