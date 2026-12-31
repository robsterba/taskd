"""Outcome router for FastAPI endpoints.

Outcomes are created by importing an outcome plan (YAML/JSON) - there
is no manual create endpoint. Plans are authored by people or AI
assistants following the reference template served at
GET /api/v1/outcomes/template.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..auth import CurrentUser, get_current_user
from ..outcome_template import OUTCOME_TEMPLATE
from ..schemas import (
    ImportPreview,
    ImportResult,
    OutcomeDetailResponse,
    OutcomeListResponse,
    OutcomeResponse,
    OutcomeUpdate,
)
from ..services.outcome_service import (
    PlanValidationError,
    delete_outcome,
    get_outcome_detail,
    import_plan,
    list_outcomes,
    outcome_response,
    update_outcome,
)

router = APIRouter(prefix="/api/v1", tags=["outcomes"])


# /outcomes/template and /outcomes/import must be declared before
# /outcomes/{outcome_id} for proper routing
@router.get("/outcomes/template")
def get_outcome_template():
    """Reference plan template (filled example) for AI-assisted authoring."""
    return Response(content=OUTCOME_TEMPLATE, media_type="text/yaml; charset=utf-8")


@router.post("/outcomes/import")
async def import_plan_endpoint(
    request: Request,
    dry_run: bool = Query(
        False,
        description="Validate and preview the plan without creating anything",
    ),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Import an outcome plan.

    The request body is the plan document: YAML text (as downloaded from
    /outcomes/template) or a JSON object with the same structure. With
    dry_run=true nothing is created and a preview with counts and
    warnings is returned.
    """
    body = await request.body()
    plan_text = body.decode("utf-8", errors="replace")
    try:
        result = import_plan(db, plan_text, dry_run=dry_run, user_id=current_user.id)
    except PlanValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if isinstance(result, ImportPreview):
        return result
    assert isinstance(result, ImportResult)
    return JSONResponse(status_code=201, content=jsonable_encoder(result))


@router.get("/outcomes", response_model=OutcomeListResponse)
def list_outcomes_endpoint(
    db: Session = Depends(get_db), current_user: CurrentUser = Depends(get_current_user)
):
    """List outcomes with progress summaries."""
    return OutcomeListResponse(outcomes=list_outcomes(db, current_user.id))


@router.get("/outcomes/{outcome_id}", response_model=OutcomeDetailResponse)
def get_outcome_endpoint(
    outcome_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get one outcome with its habits, milestones, and tasks."""
    detail = get_outcome_detail(db, outcome_id, user_id=current_user.id)
    if not detail:
        raise HTTPException(
            status_code=404, detail=f"Outcome with id {outcome_id} not found"
        )
    return detail


@router.patch("/outcomes/{outcome_id}", response_model=OutcomeResponse)
def update_outcome_endpoint(
    outcome_id: str,
    update_data: OutcomeUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Update an outcome (name, status, dates, success criteria)."""
    outcome = update_outcome(db, outcome_id, update_data, user_id=current_user.id)
    if not outcome:
        raise HTTPException(
            status_code=404, detail=f"Outcome with id {outcome_id} not found"
        )
    return outcome_response(db, outcome)


@router.delete("/outcomes/{outcome_id}", status_code=204)
def delete_outcome_endpoint(
    outcome_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Delete an outcome. Its tasks stay in the list, unlinked."""
    if not delete_outcome(db, outcome_id, user_id=current_user.id):
        raise HTTPException(
            status_code=404, detail=f"Outcome with id {outcome_id} not found"
        )
    return None
