"""Service layer for tag operations."""

from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..models import Tag, Task, TaskTag
from ..schemas import TagUpdate, TagResponse


def _task_owner_filter(user_id: Optional[str]):
    """Task ownership criterion (NULL owner = legacy anonymous mode)."""
    return Task.user_id.is_(None) if user_id is None else Task.user_id == user_id


def normalize_tag_name(name: str) -> str:
    """Normalize tag name: trim, lowercase."""
    if not name:
        return ""
    return name.strip().lower()


def get_or_create_tag(db: Session, name: str, color: Optional[str] = None) -> Tag:
    """
    Get an existing tag by normalized name, or create a new one.

    Args:
        db: Database session
        name: Tag name (will be normalized)
        color: Optional color for new tag

    Returns:
        The Tag instance
    """
    normalized = normalize_tag_name(name)
    if not normalized:
        raise ValueError("Tag name cannot be empty after normalization")

    # Check if tag exists
    existing = db.query(Tag).filter(func.lower(Tag.name) == normalized).first()
    if existing:
        return existing

    # Create new tag
    new_tag = Tag(
        name=normalized,
        color=color,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(new_tag)
    try:
        db.commit()
    except IntegrityError:
        # Another concurrent request created the same tag between our
        # existence check and this insert. Roll back and use their row.
        db.rollback()
        existing = db.query(Tag).filter(func.lower(Tag.name) == normalized).first()
        if not existing:
            raise
        return existing
    db.refresh(new_tag)
    return new_tag


def get_tag_by_name(db: Session, name: str) -> Optional[Tag]:
    """Get a tag by its name (case-insensitive)."""
    normalized = normalize_tag_name(name)
    return db.query(Tag).filter(func.lower(Tag.name) == normalized).first()


def get_tag_by_id(db: Session, tag_id: str) -> Optional[Tag]:
    """Get a tag by its ID."""
    return db.query(Tag).filter(Tag.id == tag_id).first()


def get_all_tags(db: Session, user_id: Optional[str] = None) -> List[TagResponse]:
    """Get all tags with task counts for the owning user.

    Tags are a shared namespace; the counts only include the requesting
    user's tasks.
    """
    # Query tags with their task counts
    tags = db.query(Tag).all()

    # Build response with task counts
    results = []
    for tag in tags:
        # Count the user's tasks carrying this tag
        task_count = (
            db.query(TaskTag)
            .join(Task, Task.id == TaskTag.task_id)
            .filter(TaskTag.tag_id == tag.id, _task_owner_filter(user_id))
            .count()
        )
        results.append(
            TagResponse(
                id=tag.id,
                name=tag.name,
                color=tag.color,
                created_at=tag.created_at,
                updated_at=tag.updated_at,
                task_count=task_count,
            )
        )

    return results


def update_tag(
    db: Session, name: str, update_data: TagUpdate, user_id: Optional[str] = None
) -> Optional[TagResponse]:
    """
    Update a tag by name (admin only, enforced by the router).

    Args:
        db: Database session
        name: Current tag name
        update_data: Update data
        user_id: Requesting user, for the task count in the response

    Returns:
        Updated tag response, or None if not found
    """
    tag = get_tag_by_name(db, name)
    if not tag:
        return None

    if update_data.name is not None:
        # Check if new name would conflict
        normalized_new = normalize_tag_name(update_data.name)
        existing = (
            db.query(Tag)
            .filter(func.lower(Tag.name) == normalized_new, Tag.id != tag.id)
            .first()
        )
        if existing:
            raise ValueError(f"Tag with name '{update_data.name}' already exists")
        tag.name = normalized_new

    if update_data.color is not None:
        tag.color = update_data.color

    tag.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tag)

    # Return response with updated task count
    task_count = (
        db.query(TaskTag)
        .join(Task, Task.id == TaskTag.task_id)
        .filter(TaskTag.tag_id == tag.id, _task_owner_filter(user_id))
        .count()
    )
    return TagResponse(
        id=tag.id,
        name=tag.name,
        color=tag.color,
        created_at=tag.created_at,
        updated_at=tag.updated_at,
        task_count=task_count,
    )


def delete_tag(db: Session, name: str) -> bool:
    """
    Delete a tag and remove it from all tasks.

    Args:
        db: Database session
        name: Tag name to delete

    Returns:
        True if deleted, False if not found
    """
    tag = get_tag_by_name(db, name)
    if not tag:
        return False

    # Clear the association rows through the loaded relationship: the
    # ORM then emits the task_tag DELETEs itself, avoiding a stale
    # double-delete when the collection was already eager-loaded
    tag.tasks.clear()

    # Delete the tag
    db.delete(tag)
    db.commit()
    return True


def get_or_create_tags(db: Session, tag_names: List[str]) -> List[Tag]:
    """
    Get or create multiple tags from a list of names.

    Args:
        db: Database session
        tag_names: List of tag names

    Returns:
        List of Tag instances
    """
    tags = []
    for name in tag_names:
        tag = get_or_create_tag(db, name)
        tags.append(tag)
    return tags
