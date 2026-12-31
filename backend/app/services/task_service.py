"""Service layer for task operations."""

from datetime import datetime, timezone
from typing import Optional, List, Tuple
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, and_, or_, desc, asc

from ..models import Task, Tag, TaskTag, Outcome
from ..schemas import TaskCreate, TaskUpdate, TaskResponse, TaskDetailResponse
from .tag_service import get_or_create_tags, normalize_tag_name
from .webhook_service import dispatch_event
from .semaphore_service import trigger_for_task
from ..utils.recurrence import compute_next_due_date, should_spawn_next_occurrence


# Status order for sorting
STATUS_ORDER = {
    "urgent": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "todo": 4,
    "in_progress": 5,
    "done": 6,
    "archived": 7,
}

# Priority order for sorting
PRIORITY_ORDER = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


def owned_filter(user_id: Optional[str]):
    """Ownership criterion: NULL owner in legacy anonymous mode, else the id."""
    return Task.user_id.is_(None) if user_id is None else Task.user_id == user_id


def _owned_outcome(db: Session, outcome_id: str, user_id: Optional[str]) -> bool:
    """True when the outcome exists and belongs to the requesting user."""
    outcome = db.query(Outcome).filter(Outcome.id == outcome_id).first()
    if outcome is None:
        return False
    if user_id is None:
        return outcome.user_id is None
    return outcome.user_id == user_id


def create_task(
    db: Session,
    task_data: TaskCreate,
    source: Optional[str] = None,
    user_id: Optional[str] = None,
    _emit_event: bool = True,
    _commit: bool = True,
) -> Task:
    """
    Create a new task.

    Args:
        db: Database session
        task_data: Task creation data
        source: Source of task creation (defaults to 'api')
        user_id: Owning user (None in legacy anonymous mode)
        _emit_event: Emit a task.created webhook event (False for internally
            spawned subtasks so the parent event carries the full subtree)
        _commit: Commit the task. Bulk creators (plan import) pass False
            and commit once after the whole batch, keeping the import
            atomic

    Returns:
        The created Task instance
    """
    # Validate parent_task_id exists, belongs to the same user, and is
    # not a subtask itself
    parent_task = None
    if task_data.parent_task_id:
        parent_task = (
            db.query(Task)
            .filter(Task.id == task_data.parent_task_id, owned_filter(user_id))
            .first()
        )
        if not parent_task:
            raise ValueError(
                f"Parent task with id {task_data.parent_task_id} not found"
            )
        # Check if parent is a subtask (would make this a 3rd level task)
        if parent_task.parent_task_id:
            raise ValueError("Subtasks cannot have subtasks (max nesting level is 1)")

    # Validate the outcome exists and belongs to the same user
    if task_data.outcome_id and not _owned_outcome(db, task_data.outcome_id, user_id):
        raise ValueError(f"Outcome with id {task_data.outcome_id} not found")

    # Normalize and get tags
    tags = []
    if task_data.tags:
        tags = get_or_create_tags(db, task_data.tags)

    # Create the task
    now = datetime.now(timezone.utc)
    task_dict = task_data.model_dump(exclude={"tags", "subtasks"})
    task_dict["user_id"] = user_id

    # Apply defaults for optional fields that are None
    if task_dict.get("priority") is None:
        task_dict["priority"] = "medium"
    if task_dict.get("status") is None:
        task_dict["status"] = "todo"
    if task_dict.get("source") is None:
        task_dict["source"] = "api"

    # Override source if provided via header
    if source:
        task_dict["source"] = source

    # Handle recurrence
    if task_data.recurrence:
        task_dict["recurrence"] = task_data.recurrence.model_dump()

    # Set timestamps
    task_dict["created_at"] = now
    task_dict["updated_at"] = now

    task = Task(**task_dict)

    db.add(task)
    if _commit:
        db.commit()
        db.refresh(task)
    else:
        # The Python-side id default is applied at flush; the tag
        # associations below need it
        db.flush()

    # Associate tags with the task
    for tag in tags:
        association = TaskTag(task_id=task.id, tag_id=tag.id)
        db.add(association)

    if _commit:
        db.commit()
        db.refresh(task)

    # Create subtasks if provided
    if hasattr(task_data, "subtasks") and task_data.subtasks:
        for subtask_name in task_data.subtasks:
            create_task(
                db=db,
                task_data=TaskCreate(
                    name=subtask_name, parent_task_id=task.id, source=source or "api"
                ),
                source=source or "api",
                user_id=user_id,
                _emit_event=False,
            )

    # Emit webhook event after the full task tree exists
    if _emit_event:
        dispatch_event(
            db,
            "task.created",
            get_task_detail_response(db, task).model_dump(mode="json"),
            task_id=task.id,
            user_id=user_id,
        )

    return task


def get_task(
    db: Session,
    task_id: str,
    user_id: Optional[str] = None,
    include_subtasks: bool = True,
) -> Optional[Task]:
    """
    Get a single task by ID, scoped to the owning user.

    Args:
        db: Database session
        task_id: Task ID
        user_id: Owning user (None in legacy anonymous mode)
        include_subtasks: Whether to eager load subtasks

    Returns:
        Task instance or None
    """
    query = db.query(Task).filter(Task.id == task_id, owned_filter(user_id))
    if include_subtasks:
        query = query.options(joinedload(Task.subtasks), joinedload(Task.tags))
    return query.first()


def list_tasks(
    db: Session,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    tag: Optional[List[str]] = None,
    source: Optional[str] = None,
    exclude_source: Optional[List[str]] = None,
    parent: Optional[str] = None,
    due_before: Optional[datetime] = None,
    due_after: Optional[datetime] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    user_id: Optional[str] = None,
) -> Tuple[List[Task], int]:
    """
    List tasks with filtering and pagination, scoped to the owning user.

    Args:
        db: Database session
        status: Filter by status
        priority: Filter by priority
        tag: List of tag names to filter by (AND logic)
        source: Filter by creation source
        exclude_source: List of sources to exclude from the result
        parent: 'none' for top-level only, or a task ID for subtasks
        due_before: Filter tasks due before this date
        due_after: Filter tasks due after this date
        search: Substring search on name and description
        sort: Field to sort by (prefix '-' for descending)
        limit: Max results per page
        offset: Page offset
        user_id: Owning user (None in legacy anonymous mode)

    Returns:
        Tuple of (tasks, total_count)
    """
    query = db.query(Task).options(joinedload(Task.tags)).filter(owned_filter(user_id))

    # Build filters
    filters = []

    if status:
        filters.append(Task.status == status)

    if priority:
        filters.append(Task.priority == priority)

    if source:
        filters.append(Task.source == source)

    if exclude_source:
        filters.append(Task.source.notin_(exclude_source))

    if parent == "none":
        filters.append(Task.parent_task_id.is_(None))
    elif parent and parent != "none":
        filters.append(Task.parent_task_id == parent)

    if due_before:
        if not due_before.tzinfo:
            due_before = due_before.replace(tzinfo=timezone.utc)
        filters.append(Task.due_date <= due_before)

    if due_after:
        if not due_after.tzinfo:
            due_after = due_after.replace(tzinfo=timezone.utc)
        filters.append(Task.due_date >= due_after)

    if search:
        search_pattern = f"%{search}%"
        filters.append(
            or_(Task.name.ilike(search_pattern), Task.description.ilike(search_pattern))
        )

    # Tag filtering
    if tag:
        # Get tag IDs for all specified tags. Tasks must have ALL of
        # them, so if any requested tag does not exist, no task can
        # match and we must return no results (not all tasks).
        normalized_tags = {normalize_tag_name(t) for t in tag}
        tag_ids = (
            db.query(Tag.id).filter(func.lower(Tag.name).in_(normalized_tags)).all()
        )
        tag_ids = [tid for (tid,) in tag_ids]

        if len(tag_ids) != len(normalized_tags):
            # One or more requested tags do not exist
            return [], 0

        # For each tag, we need to find tasks that have ALL of them
        for tag_id in tag_ids:
            query = query.filter(
                Task.id.in_(db.query(TaskTag.task_id).filter(TaskTag.tag_id == tag_id))
            )

    # Apply all filters
    if filters:
        query = query.filter(and_(*filters))

    # Get total count before pagination
    total = query.count()

    # Apply sorting
    if sort:
        sort_field = sort.lstrip("-")
        sort_direction = desc if sort.startswith("-") else asc

        # Map sort field to actual column
        sort_mapping = {
            "created_at": Task.created_at,
            "updated_at": Task.updated_at,
            "due_date": Task.due_date,
            "priority": Task.priority,
            "name": Task.name,
        }

        if sort_field in sort_mapping:
            query = query.order_by(sort_direction(sort_mapping[sort_field]))
        elif sort_field == "status":
            # Custom sorting for status
            query = query.order_by(
                sort_direction(func.coalesce(STATUS_ORDER[Task.status], 999))
            )
        elif sort_field == "priority_order":
            # Custom sorting for priority
            query = query.order_by(
                sort_direction(func.coalesce(PRIORITY_ORDER[Task.priority], 999))
            )
    else:
        # Default sort: created_at descending
        query = query.order_by(desc(Task.created_at))

    # Apply pagination
    tasks = query.offset(offset).limit(limit).all()

    return tasks, total


def get_task_sources(db: Session, user_id: Optional[str] = None) -> List[str]:
    """
    Distinct task creation sources for the owning user, alphabetically
    ordered.

    Used by the GUI to discover which integrations (e.g.
    docker-update-checker) have created tasks, without scanning the
    full task list.
    """
    rows = (
        db.query(Task.source)
        .filter(owned_filter(user_id))
        .distinct()
        .order_by(asc(Task.source))
        .all()
    )
    return [row[0] for row in rows if row[0]]


def sync_parent_status(db: Session, parent_task_id: str) -> Optional[Task]:
    """
    Derive a parent task's status from subtask completion.

    While the parent is 'todo' or 'in_progress', its status tracks its
    subtasks: any completed subtask means 'in_progress', none means 'todo'.
    A parent manually marked 'done' or 'archived' keeps its status.

    Does not commit; callers persist the change alongside their own.

    Args:
        db: Database session
        parent_task_id: ID of the parent task to sync

    Returns:
        The parent Task if its status changed, otherwise None
    """
    parent = db.query(Task).filter(Task.id == parent_task_id).first()
    if not parent or parent.status not in ("todo", "in_progress"):
        return None

    # The caller's pending subtask change must be visible to the count
    db.flush()
    done_subtasks = (
        db.query(Task)
        .filter(Task.parent_task_id == parent.id, Task.status == "done")
        .count()
    )

    derived_status = "in_progress" if done_subtasks > 0 else "todo"
    if parent.status == derived_status:
        return None

    parent.status = derived_status
    return parent


def update_task(
    db: Session,
    task_id: str,
    update_data: TaskUpdate,
    requester_source: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Optional[Task]:
    """
    Update a task, scoped to the owning user.

    Args:
        db: Database session
        task_id: Task ID
        update_data: Update data
        requester_source: Value of the request's source header, if any.
            Identifies integration-initiated updates (DUC reconcile),
            which do not trigger Semaphore deployments.
        user_id: Owning user (None in legacy anonymous mode)

    Returns:
        Updated Task instance or None (not found or not owned)
    """
    task = db.query(Task).filter(Task.id == task_id, owned_filter(user_id)).first()
    if not task:
        return None

    # Capture pre-update status to distinguish completed from updated events
    previous_status = task.status

    # Prevent creating subtasks of subtasks, and cross-user parenting
    if update_data.parent_task_id:
        parent_task = (
            db.query(Task)
            .filter(Task.id == update_data.parent_task_id, owned_filter(user_id))
            .first()
        )
        if not parent_task:
            raise ValueError(
                f"Parent task with id {update_data.parent_task_id} not found"
            )
        if parent_task.parent_task_id:
            raise ValueError("Subtasks cannot have subtasks (max nesting level is 1)")

    # The outcome must exist and belong to the same user
    if update_data.outcome_id and not _owned_outcome(
        db, update_data.outcome_id, user_id
    ):
        raise ValueError(f"Outcome with id {update_data.outcome_id} not found")

    # Update fields
    if update_data.name is not None:
        task.name = update_data.name
    if update_data.description is not None:
        task.description = update_data.description
    if update_data.status is not None:
        task.status = update_data.status
    if update_data.priority is not None:
        task.priority = update_data.priority
    if update_data.due_date is not None:
        task.due_date = update_data.due_date
    if update_data.parent_task_id is not None:
        task.parent_task_id = update_data.parent_task_id
    if update_data.recurrence is not None:
        task.recurrence = (
            update_data.recurrence.model_dump() if update_data.recurrence else None
        )
    if update_data.source is not None:
        task.source = update_data.source
    if update_data.outcome_id is not None:
        task.outcome_id = update_data.outcome_id

    # Update tags
    if update_data.tags is not None:
        # Clear existing tag associations
        db.query(TaskTag).filter(TaskTag.task_id == task.id).delete()

        # Add new tags
        tags = get_or_create_tags(db, update_data.tags)
        for tag in tags:
            association = TaskTag(task_id=task.id, tag_id=tag.id)
            db.add(association)

    task.updated_at = datetime.now(timezone.utc)

    # Completing a docker-update-checker task triggers its Semaphore
    # deployment BEFORE the change is committed: a trigger failure
    # (SemaphoreTriggerError, surfaced as 502) leaves the task at its
    # previous status, so a "done" task always means the job fired.
    # On success the summary rides on the task instance as _semaphore_trigger
    # for the router to surface as an X-Semaphore-Trigger response header
    # (the GUI turns it into a toast; it is not a column and not persisted).
    if previous_status != "done" and task.status == "done":
        task._semaphore_trigger = trigger_for_task(db, task, requester_source)

    # Subtask status changes derive the parent's status while it is active
    parent_changed = None
    if task.parent_task_id:
        parent_changed = sync_parent_status(db, task.parent_task_id)
        if parent_changed:
            parent_changed.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(task)

    # Emit webhook event: completion is its own event type
    if previous_status != "done" and task.status == "done":
        event_type = "task.completed"
    else:
        event_type = "task.updated"
    dispatch_event(
        db,
        event_type,
        get_task_detail_response(db, task).model_dump(mode="json"),
        task_id=task.id,
        user_id=task.user_id,
    )

    if parent_changed:
        db.refresh(parent_changed)
        dispatch_event(
            db,
            "task.updated",
            get_task_detail_response(db, parent_changed).model_dump(mode="json"),
            task_id=parent_changed.id,
            user_id=parent_changed.user_id,
        )

    return task


def delete_task(db: Session, task_id: str, user_id: Optional[str] = None) -> bool:
    """
    Delete a task and its subtasks, scoped to the owning user.

    Args:
        db: Database session
        task_id: Task ID
        user_id: Owning user (None in legacy anonymous mode)

    Returns:
        True if deleted, False if not found
    """
    task = db.query(Task).filter(Task.id == task_id, owned_filter(user_id)).first()
    if not task:
        return False

    # Snapshot the task (with subtasks) before deletion for the webhook payload
    task_snapshot = get_task_detail_response(db, task).model_dump(mode="json")

    # Delete the task (cascade will handle subtasks due to relationship config)
    db.delete(task)
    db.commit()

    dispatch_event(
        db, "task.deleted", task_snapshot, task_id=task_id, user_id=task.user_id
    )
    return True


def complete_task(
    db: Session,
    task_id: str,
    requester_source: Optional[str] = None,
    user_id: Optional[str] = None,
) -> Optional[Task]:
    """
    Mark a task as done, scoped to the owning user. If it's recurring,
    spawn the next occurrence (which inherits the owner).

    Args:
        db: Database session
        task_id: Task ID
        requester_source: Value of the request's source header, if any.
            Identifies integration-initiated completions (DUC reconcile),
            which do not trigger Semaphore deployments.
        user_id: Owning user (None in legacy anonymous mode)

    Returns:
        The original task (now marked as done)
    """
    task = db.query(Task).filter(Task.id == task_id, owned_filter(user_id)).first()
    if not task:
        return None

    # Only update if not already done
    if task.status != "done":
        # Completing a docker-update-checker task triggers its Semaphore
        # deployment BEFORE the change is committed — see update_task.
        task._semaphore_trigger = trigger_for_task(db, task, requester_source)

        task.status = "done"
        task.updated_at = datetime.now(timezone.utc)

        # Completing a subtask derives the parent's status while it is active
        parent_changed = None
        if task.parent_task_id:
            parent_changed = sync_parent_status(db, task.parent_task_id)
            if parent_changed:
                parent_changed.updated_at = datetime.now(timezone.utc)

        # Spawn next occurrence if recurring (None when the recurrence
        # chain has ended: its rule has an 'until' bound that the next
        # occurrence would fall past)
        spawned_task = None
        if should_spawn_next_occurrence(task):
            spawned_task = clone_task_for_recurrence(db, task)
            if spawned_task is not None:
                db.add(spawned_task)

        db.commit()
        db.refresh(task)

        dispatch_event(
            db,
            "task.completed",
            get_task_detail_response(db, task).model_dump(mode="json"),
            task_id=task.id,
            user_id=task.user_id,
        )

        if parent_changed:
            db.refresh(parent_changed)
            dispatch_event(
                db,
                "task.updated",
                get_task_detail_response(db, parent_changed).model_dump(mode="json"),
                task_id=parent_changed.id,
                user_id=parent_changed.user_id,
            )

        # The next occurrence of a recurring task is a new task in the system
        if spawned_task is not None:
            db.refresh(spawned_task)
            dispatch_event(
                db,
                "task.created",
                get_task_detail_response(db, spawned_task).model_dump(mode="json"),
                task_id=spawned_task.id,
                user_id=spawned_task.user_id,
            )

    return task


def clone_task_for_recurrence(db: Session, original_task: Task) -> Optional[Task]:
    """
    Create a new task as the next occurrence of a recurring task.

    The next due date is anchored to the completed occurrence's due
    date and rolled forward past missed intervals (see
    utils/recurrence.compute_next_due_date).

    Args:
        db: Database session
        original_task: The original recurring task

    Returns:
        The new task instance, or None when the recurrence chain has
        ended (the rule's 'until' bound is past)
    """
    new_due_date = compute_next_due_date(
        original_task.due_date, original_task.recurrence
    )
    if new_due_date is None:
        return None

    now = datetime.now(timezone.utc)

    # Create new task with same properties except status, id, and dates;
    # ownership follows the original task
    new_task = Task(
        name=original_task.name,
        description=original_task.description,
        status="todo",  # Reset to todo
        priority=original_task.priority,
        due_date=new_due_date,
        parent_task_id=original_task.parent_task_id,
        outcome_id=original_task.outcome_id,
        recurrence=original_task.recurrence,  # Keep recurrence rule
        source=original_task.source,
        user_id=original_task.user_id,
        created_at=now,
        updated_at=now,
    )

    db.add(new_task)
    db.commit()
    db.refresh(new_task)

    # Copy tags
    for tag in original_task.tags:
        association = TaskTag(task_id=new_task.id, tag_id=tag.id)
        db.add(association)

    db.commit()
    db.refresh(new_task)

    return new_task


def get_changed_tasks(
    db: Session, since: datetime, user_id: Optional[str] = None
) -> List[Task]:
    """
    Get tasks changed since a specific timestamp, scoped to the owning
    user.

    Args:
        db: Database session
        since: Timestamp to filter from
        user_id: Owning user (None in legacy anonymous mode)

    Returns:
        List of tasks changed since the timestamp
    """
    if not since.tzinfo:
        since = since.replace(tzinfo=timezone.utc)

    return (
        db.query(Task)
        .filter(Task.updated_at > since, owned_filter(user_id))
        .order_by(Task.updated_at)
        .all()
    )


def get_task_detail_response(db: Session, task: Task) -> TaskDetailResponse:
    """
    Convert a task to a detailed response with subtasks.

    Args:
        db: Database session
        task: Task instance

    Returns:
        TaskDetailResponse
    """
    subtasks = (
        db.query(Task)
        .filter(Task.parent_task_id == task.id)
        .options(joinedload(Task.tags))
        .all()
    )

    return TaskDetailResponse(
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
        subtasks=[
            TaskResponse(
                id=st.id,
                name=st.name,
                description=st.description,
                status=st.status,
                priority=st.priority,
                due_date=st.due_date,
                parent_task_id=st.parent_task_id,
                recurrence=st.recurrence,
                source=st.source,
                tags=[tag.name for tag in st.tags] if st.tags else [],
                outcome_id=st.outcome_id,
                created_at=st.created_at,
                updated_at=st.updated_at,
            )
            for st in subtasks
        ],
    )
