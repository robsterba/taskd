"""Task router for FastAPI endpoints."""

from datetime import datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..auth import CurrentUser, get_current_user
from ..schemas import (
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskDetailResponse,
    TaskListResponse,
    TaskChangeResponse,
    TaskSourcesResponse,
)
from ..services.task_service import (
    create_task,
    get_task,
    list_tasks,
    update_task,
    delete_task,
    complete_task,
    get_changed_tasks,
    get_task_detail_response,
    get_task_sources,
)
from ..services.semaphore_service import SemaphoreTriggerError
from ..models import Task

router = APIRouter(prefix="/api/v1", tags=["tasks"])


def latin1_safe(value: str) -> str:
    """HTTP headers are latin-1; drop anything outside it."""
    return value.encode("latin-1", "replace").decode("latin-1")


def _task_json_response(task, headers=None):
    """Serialize a task to the TaskResponse payload with extra headers."""
    response = TaskResponse(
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
    return JSONResponse(
        content=jsonable_encoder(response), headers=headers or {}, status_code=200
    )


@router.get("/tasks", response_model=TaskListResponse)
def list_tasks_endpoint(
    db: Session = Depends(get_db),
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    tag: Optional[List[str]] = Query(
        None, description="Filter by tag names (AND logic)"
    ),
    source: Optional[str] = Query(None, description="Filter by creation source"),
    exclude_source: Optional[List[str]] = Query(
        None, description="Exclude tasks with these creation sources"
    ),
    parent: Optional[str] = Query(
        None, description="'none' for top-level only, or task ID for subtasks"
    ),
    due_before: Optional[datetime] = Query(
        None, description="Filter tasks due before this date"
    ),
    due_after: Optional[datetime] = Query(
        None, description="Filter tasks due after this date"
    ),
    search: Optional[str] = Query(
        None, description="Search substring in name and description"
    ),
    sort: Optional[str] = Query(
        None, description="Sort field (prefix '-' for descending)"
    ),
    limit: int = Query(100, ge=1, le=500, description="Max results per page"),
    offset: int = Query(0, ge=0, description="Page offset"),
    current_user: CurrentUser = Depends(get_current_user),
):
    """List tasks with filtering and pagination."""
    tasks, total = list_tasks(
        db=db,
        status=status,
        priority=priority,
        tag=tag,
        source=source,
        exclude_source=exclude_source,
        parent=parent,
        due_before=due_before,
        due_after=due_after,
        search=search,
        sort=sort,
        limit=limit,
        offset=offset,
        user_id=current_user.id,
    )

    # Convert tasks to response format (extract tag names)
    task_responses = []
    for task in tasks:
        tag_names = [tag.name for tag in task.tags] if task.tags else []
        task_responses.append(
            TaskResponse(
                id=task.id,
                name=task.name,
                description=task.description,
                status=task.status,
                priority=task.priority,
                due_date=task.due_date,
                parent_task_id=task.parent_task_id,
                recurrence=task.recurrence,
                source=task.source,
                tags=tag_names,
                outcome_id=task.outcome_id,
                created_at=task.created_at,
                updated_at=task.updated_at,
            )
        )

    return TaskListResponse(
        tasks=task_responses, total=total, limit=limit, offset=offset
    )


@router.post("/tasks", response_model=TaskResponse, status_code=201)
def create_task_endpoint(
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    source: Optional[str] = Header(None, description="Source of task creation"),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Create a new task."""
    # Use source from header if provided, otherwise from body, otherwise default to "api"
    effective_source = source or task_data.source or "api"

    try:
        task = create_task(
            db, task_data, source=effective_source, user_id=current_user.id
        )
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
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# GET /tasks/changed and /tasks/sources must come before GET /tasks/{task_id}
# for proper routing
@router.get("/tasks/sources", response_model=TaskSourcesResponse)
def get_task_sources_endpoint(
    db: Session = Depends(get_db), current_user: CurrentUser = Depends(get_current_user)
):
    """Distinct task creation sources, for GUI integration view discovery."""
    return TaskSourcesResponse(sources=get_task_sources(db, current_user.id))


@router.get("/tasks/changed", response_model=TaskChangeResponse)
def get_changed_tasks_endpoint(
    since: datetime = Query(..., description="ISO datetime to filter from"),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get tasks changed since a specific timestamp."""
    if not since.tzinfo:
        since = since.replace(tzinfo=timezone.utc)

    tasks = get_changed_tasks(db, since, user_id=current_user.id)

    # Convert tasks to response format (extract tag names)
    task_responses = []
    for task in tasks:
        tag_names = [tag.name for tag in task.tags] if task.tags else []
        task_responses.append(
            TaskResponse(
                id=task.id,
                name=task.name,
                description=task.description,
                status=task.status,
                priority=task.priority,
                due_date=task.due_date,
                parent_task_id=task.parent_task_id,
                recurrence=task.recurrence,
                source=task.source,
                tags=tag_names,
                outcome_id=task.outcome_id,
                created_at=task.created_at,
                updated_at=task.updated_at,
            )
        )

    return TaskChangeResponse(tasks=task_responses, since=since)


@router.get("/tasks/{task_id}", response_model=TaskDetailResponse)
def get_task_endpoint(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get a single task with subtasks and tags."""
    task = get_task(db, task_id, user_id=current_user.id, include_subtasks=True)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task with id {task_id} not found")

    # Convert to detail response
    return get_task_detail_response(db, task)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task_endpoint(
    task_id: str,
    update_data: TaskUpdate,
    db: Session = Depends(get_db),
    source: Optional[str] = Header(
        None, description="Source of the request; integrations identify themselves"
    ),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Partially update a task."""
    try:
        task = update_task(
            db,
            task_id,
            update_data,
            requester_source=source,
            user_id=current_user.id,
        )
    except SemaphoreTriggerError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not task:
        raise HTTPException(status_code=404, detail=f"Task with id {task_id} not found")

    # Deployment-trigger summary ("Semaphore: <template> (task <id>)"), set
    # when completing a docker-update-checker task fired a semaphore job.
    headers = {}
    trigger_summary = getattr(task, "_semaphore_trigger", None)
    if trigger_summary:
        headers["X-Semaphore-Trigger"] = latin1_safe(trigger_summary)

    return _task_json_response(task, headers)


@router.post("/tasks/{task_id}/complete", response_model=TaskResponse)
def complete_task_endpoint(
    task_id: str,
    db: Session = Depends(get_db),
    source: Optional[str] = Header(
        None, description="Source of the request; integrations identify themselves"
    ),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Mark a task as done. If recurring, spawns next occurrence."""
    try:
        task = complete_task(
            db, task_id, requester_source=source, user_id=current_user.id
        )
    except SemaphoreTriggerError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if not task:
        raise HTTPException(status_code=404, detail=f"Task with id {task_id} not found")

    # Add warning header if parent task still has incomplete subtasks
    headers = {}
    if task.parent_task_id:
        parent_task = db.query(Task).filter(Task.id == task.parent_task_id).first()
        if parent_task:
            # Check if parent has incomplete subtasks
            incomplete_subtasks = (
                db.query(Task)
                .filter(
                    Task.parent_task_id == parent_task.id,
                    Task.status != "done",
                    Task.status != "archived",
                )
                .count()
            )
            if incomplete_subtasks > 0:
                headers["X-Warning"] = "Parent task has incomplete subtasks"

    # Deployment-trigger summary — see the PATCH endpoint above
    trigger_summary = getattr(task, "_semaphore_trigger", None)
    if trigger_summary:
        headers["X-Semaphore-Trigger"] = latin1_safe(trigger_summary)

    return _task_json_response(task, headers)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task_endpoint(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Delete a task and its subtasks."""
    if not delete_task(db, task_id, user_id=current_user.id):
        raise HTTPException(status_code=404, detail=f"Task with id {task_id} not found")
    return None
