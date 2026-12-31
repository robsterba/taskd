"""Auth router: bootstrap, login/logout, user management, API tokens."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyHeader
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..auth import (
    CurrentUser,
    clear_session_cookie,
    create_session,
    create_token,
    delete_session,
    hash_password,
    login_throttle,
    require_admin,
    resolve_current_user,
    set_session_cookie,
    users_exist,
    verify_password,
)
from ..database import get_db
from ..models import AuthSession, AuthToken, Outcome, Task, User, Webhook
from ..schemas import (
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    TokenCreate,
    TokenListResponse,
    TokenResponse,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _resolve_or_none(request: Request, db: Session) -> CurrentUser | None:
    return resolve_current_user(request, request.headers.get("x-api-key"), db)


def _require_real_user(request: Request, db: Session) -> CurrentUser:
    current = _resolve_or_none(request, db)
    if current is None or current.id is None:
        raise HTTPException(status_code=401, detail="Invalid or missing credentials")
    return current


@router.get("/me", response_model=CurrentUserResponse)
def whoami(request: Request, db: Session = Depends(get_db)):
    """Report the current identity so the GUI can route itself.

    Always 200: setup_required tells the GUI to show the first-run
    bootstrap wizard; authenticated=False with setup_required=False
    means the login page should be shown.
    """
    setup_required = not users_exist(db)
    current = _resolve_or_none(request, db)
    if current is None:
        return CurrentUserResponse(
            authenticated=False,
            setup_required=setup_required,
            anonymous_admin=False,
            user=None,
        )
    user = db.get(User, current.id) if current.id is not None else None
    return CurrentUserResponse(
        authenticated=current.id is not None,
        setup_required=setup_required,
        anonymous_admin=current.id is None,
        user=UserResponse.model_validate(user) if user is not None else None,
    )


@router.post("/bootstrap", response_model=UserResponse)
def bootstrap(
    data: UserCreate,
    response: Response,
    db: Session = Depends(get_db),
):
    """Create the first account (admin) and adopt all existing data.

    Only valid while the users table is empty. All tasks, outcomes and
    webhooks with NULL user_id are backfilled to the new admin, so a
    pre-multi-user database becomes that admin's data atomically.
    """
    if users_exist(db):
        raise HTTPException(
            status_code=409,
            detail="Setup already completed; ask an admin for an account",
        )
    if db.execute(select(User).where(User.username == data.username)).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    admin = User(
        username=data.username,
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        is_admin=True,
        is_active=True,
    )
    db.add(admin)
    db.flush()
    db.execute(update(Task).where(Task.user_id.is_(None)).values(user_id=admin.id))
    db.execute(
        update(Outcome).where(Outcome.user_id.is_(None)).values(user_id=admin.id)
    )
    db.execute(
        update(Webhook).where(Webhook.user_id.is_(None)).values(user_id=admin.id)
    )
    db.commit()
    db.refresh(admin)
    token = create_session(db, admin)
    set_session_cookie(response, token)
    return admin


@router.post("/login", response_model=UserResponse)
def login(
    data: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Password login; sets the session cookie."""
    if not users_exist(db):
        raise HTTPException(
            status_code=409, detail="No accounts exist yet; run setup first"
        )
    login_throttle.check(data.username)
    user = db.execute(
        select(User).where(User.username == data.username)
    ).scalar_one_or_none()
    if user is None or not verify_password(data.password, user.password_hash):
        login_throttle.record_failure(data.username)
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")
    login_throttle.clear(data.username)
    token = create_session(db, user)
    set_session_cookie(response, token)
    return user


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Delete the current session (if any) and clear the cookie."""
    cookie = request.cookies.get("taskd_session")
    if cookie:
        delete_session(db, cookie)
    clear_session_cookie(response)
    return {"ok": True}


@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Self-service password change for the logged-in user."""
    current = _require_real_user(request, db)
    user = db.get(User, current.id)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or missing credentials")
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# User management (admin only)
# ---------------------------------------------------------------------------


@router.get("/users", response_model=UserListResponse)
def list_users(
    admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)
):
    users = db.execute(select(User).order_by(User.created_at)).scalars().all()
    return UserListResponse(users=users)


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    data: UserCreate,
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.execute(select(User).where(User.username == data.username)).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        is_admin=data.is_admin,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    data: UserUpdate,
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    # An admin cannot lock themselves out of the instance
    if user.id == admin.id and (data.is_active is False or data.is_admin is False):
        raise HTTPException(
            status_code=400, detail="You cannot demote or deactivate your own account"
        )

    if data.password is not None:
        user.password_hash = hash_password(data.password)
    if data.display_name is not None:
        user.display_name = data.display_name
    if data.is_admin is not None:
        user.is_admin = data.is_admin
    if data.is_active is not None:
        user.is_active = data.is_active
        if not user.is_active:
            # Deactivation invalidates live sessions immediately
            db.query(AuthSession).filter(AuthSession.user_id == user.id).delete(
                synchronize_session=False
            )

    # Keep at least one active admin (flush so the count sees pending
    # changes despite autoflush=False)
    db.flush()
    active_admins = (
        db.execute(
            select(User).where(User.is_admin.is_(True), User.is_active.is_(True))
        )
        .scalars()
        .all()
    )
    if len(active_admins) == 0:
        raise HTTPException(
            status_code=400, detail="Cannot remove the last active admin"
        )
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Personal API tokens (each user manages their own)
# ---------------------------------------------------------------------------


@router.get("/tokens", response_model=TokenListResponse)
def list_tokens(
    request: Request,
    db: Session = Depends(get_db),
):
    current = _require_real_user(request, db)
    tokens = (
        db.execute(
            select(AuthToken)
            .where(AuthToken.user_id == current.id)
            .order_by(AuthToken.created_at)
        )
        .scalars()
        .all()
    )
    return TokenListResponse(tokens=tokens)


@router.post("/tokens", response_model=TokenResponse, status_code=201)
def create_personal_token(
    data: TokenCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    current = _require_real_user(request, db)
    token, row = create_token(db, current.id, data.name)
    return TokenResponse.model_validate(row).model_copy(update={"token": token})


@router.delete("/tokens/{token_id}", status_code=204)
def delete_personal_token(
    token_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    current = _require_real_user(request, db)
    token = db.get(AuthToken, token_id)
    if token is None or token.user_id != current.id:
        raise HTTPException(status_code=404, detail="Token not found")
    db.delete(token)
    db.commit()
    return None
