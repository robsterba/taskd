"""Tag router for FastAPI endpoints.

Tags are a shared namespace across users: everyone can use any tag,
and the list shows per-user task counts. Renaming or deleting a tag
affects everyone, so those operations are admin-only.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..auth import CurrentUser, get_current_user, require_admin
from ..schemas import TagResponse, TagUpdate
from ..services.tag_service import get_all_tags, update_tag, delete_tag

router = APIRouter(prefix="/api/v1", tags=["tags"])


@router.get("/tags", response_model=List[TagResponse])
def list_tags(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """List all tags with the requesting user's task counts."""
    return get_all_tags(db, current_user.id)


@router.patch("/tags/{name}", response_model=TagResponse)
def update_tag_endpoint(
    name: str,
    update_data: TagUpdate,
    db: Session = Depends(get_db),
    admin: CurrentUser = Depends(require_admin),
):
    """Rename a tag or update its color (admin only)."""
    try:
        result = update_tag(db, name, update_data, user_id=admin.id)
        if not result:
            raise HTTPException(status_code=404, detail=f"Tag '{name}' not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/tags/{name}", status_code=204)
def delete_tag_endpoint(
    name: str,
    db: Session = Depends(get_db),
    admin: CurrentUser = Depends(require_admin),
):
    """Delete a tag and remove it from all tasks (admin only)."""
    if not delete_tag(db, name):
        raise HTTPException(status_code=404, detail=f"Tag '{name}' not found")
    return None
