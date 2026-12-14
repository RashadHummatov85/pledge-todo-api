"""HTTP endpoints under /v1."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from . import __version__, domain, repo
from .auth import current_user, hash_api_key, new_api_key
from .deps import get_conn
from .errors import ApiError
from .schemas import (
    ErrorResponse,
    Health,
    Task,
    TaskCreate,
    TaskPage,
    TaskState,
    TaskUpdate,
    User,
    UserCreate,
    UserCreated,
)

_DESCRIPTIONS = {
    401: "Missing or invalid API key.",
    404: "The task does not exist or belongs to another user.",
    409: "The requested state change is not allowed.",
    422: "The input failed validation.",
    429: "Rate limit exceeded. See the Retry-After header.",
    500: "Unexpected server error.",
    504: "The request timed out.",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Document error responses that share the ErrorResponse schema."""
    return {
        code: {"model": ErrorResponse, "description": _DESCRIPTIONS[code]}
        for code in (*codes, 500, 504)
    }


router = APIRouter(prefix="/v1")
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
CurrentUser = Annotated[repo.UserRow, Depends(current_user)]
TaskId = Annotated[str, Path(min_length=1, max_length=64, description="Task ID (UUID).")]


def _to_task(row: dict[str, Any], today: date) -> Task:
    state = TaskState(row["state"])
    due = date.fromisoformat(row["due_date"]) if row["due_date"] else None
    return Task.model_validate(
        {**row, "state": state, "due_date": due, "overdue": domain.is_overdue(state, due, today)}
    )


def _not_found(task_id: str) -> ApiError:
    return ApiError(404, "task_not_found", f"Task {task_id} was not found.")


# ---------- health ----------


@router.get(
    "/health",
    tags=["health"],
    summary="Liveness and database check",
    response_model=Health,
    responses={503: {"model": Health, "description": "The database is unreachable."}},
)
def health(request: Request) -> JSONResponse:
    db_ok = request.app.state.db.ping()
    body = Health(
        status="ok" if db_ok else "degraded",
        version=__version__,
        database="ok" if db_ok else "unreachable",
    )
    return JSONResponse(body.model_dump(), status_code=200 if db_ok else 503)


# ---------- users ----------


@router.post(
    "/users",
    tags=["users"],
    summary="Register and receive an API key",
    status_code=201,
    response_model=UserCreated,
    responses=errors(422, 429),
)
def register(body: UserCreate, request: Request, conn: Conn) -> UserCreated:
    api_key = new_api_key()
    user = repo.create_user(
        conn, body.name, hash_api_key(api_key, request.app.state.settings.key_pepper)
    )
    return UserCreated(id=user.id, name=user.name, created_at=user.created_at, api_key=api_key)


@router.get(
    "/users/me",
    tags=["users"],
    summary="The user who owns the API key",
    response_model=User,
    responses=errors(401, 429),
)
def me(user: CurrentUser) -> User:
    return User(id=user.id, name=user.name, created_at=user.created_at)


# ---------- tasks ----------


@router.get(
    "/tasks",
    tags=["tasks"],
    summary="List your tasks",
    response_model=TaskPage,
    responses=errors(401, 422, 429),
)
def list_tasks(
    user: CurrentUser,
    conn: Conn,
    state: Annotated[
        list[TaskState] | None, Query(description="Repeat to match several states.")
    ] = None,
    due_before: Annotated[date | None, Query(description="Due on or before this date.")] = None,
    due_after: Annotated[date | None, Query(description="Due on or after this date.")] = None,
    overdue: Annotated[bool, Query(description="Only open tasks past their due date.")] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskPage:
    if due_before and due_after and due_after > due_before:
        raise ApiError(
            422,
            "validation_failed",
            "due_after must not be later than due_before.",
            [{"field": "query.due_after", "message": "must be <= due_before"}],
        )
    today = repo.utc_today()
    rows, total = repo.list_tasks(
        conn,
        user.id,
        states=state,
        due_before=due_before,
        due_after=due_after,
        overdue_on=today if overdue else None,
        limit=limit,
        offset=offset,
    )
    return TaskPage(
        items=[_to_task(r, today) for r in rows], total=total, limit=limit, offset=offset
    )


@router.post(
    "/tasks",
    tags=["tasks"],
    summary="Commit to a new task",
    status_code=201,
    response_model=Task,
    responses=errors(401, 422, 429),
)
def create_task(body: TaskCreate, user: CurrentUser, conn: Conn, response: Response) -> Task:
    today = repo.utc_today()
    if body.due_date and not domain.due_date_allowed(body.due_date, today):
        raise ApiError(
            422,
            "validation_failed",
            "due_date is in the past.",
            [{"field": "body.due_date", "message": "must not be in the past"}],
        )
    row = repo.create_task(conn, user.id, body.title, body.notes, body.due_date)
    response.headers["Location"] = f"/v1/tasks/{row['id']}"
    return _to_task(row, today)


@router.get(
    "/tasks/{task_id}",
    tags=["tasks"],
    summary="Get one task",
    response_model=Task,
    responses=errors(401, 404, 422, 429),
)
def get_task(task_id: TaskId, user: CurrentUser, conn: Conn) -> Task:
    row = repo.get_task(conn, user.id, task_id)
    if row is None:
        raise _not_found(task_id)
    return _to_task(row, repo.utc_today())


@router.patch(
    "/tasks/{task_id}",
    tags=["tasks"],
    summary="Edit a task or move it to another state",
    description=(
        "Allowed state changes: todo → doing | done | dropped; doing → todo | done | dropped; "
        "done → todo; dropped → todo. Moving to `done` sets `completed_at`; leaving `done` "
        "clears it."
    ),
    response_model=Task,
    responses=errors(401, 404, 409, 422, 429),
)
def update_task(task_id: TaskId, body: TaskUpdate, user: CurrentUser, conn: Conn) -> Task:
    row = repo.get_task(conn, user.id, task_id)
    if row is None:
        raise _not_found(task_id)
    sent = body.model_fields_set
    today = repo.utc_today()
    changes: dict[str, Any] = {}

    if "title" in sent:
        if body.title is None:
            raise ApiError(
                422,
                "validation_failed",
                "title cannot be null.",
                [{"field": "body.title", "message": "must not be null"}],
            )
        changes["title"] = body.title
    if "notes" in sent:
        changes["notes"] = body.notes
    if "due_date" in sent:
        if body.due_date and not domain.due_date_allowed(body.due_date, today):
            raise ApiError(
                422,
                "validation_failed",
                "due_date is in the past.",
                [{"field": "body.due_date", "message": "must not be in the past"}],
            )
        changes["due_date"] = body.due_date.isoformat() if body.due_date else None
    if "state" in sent and body.state is not None:
        current = TaskState(row["state"])
        target = body.state
        if not domain.can_transition(current, target):
            raise ApiError(
                409,
                "invalid_transition",
                f"A task cannot move from '{current.value}' to '{target.value}'.",
            )
        if target != current:
            changes["state"] = target.value
            changes["completed_at"] = (
                repo.utc_now().isoformat() if target == TaskState.done else None
            )

    updated = repo.update_task(conn, user.id, task_id, changes)
    if updated is None:  # deleted concurrently
        raise _not_found(task_id)
    return _to_task(updated, today)


@router.delete(
    "/tasks/{task_id}",
    tags=["tasks"],
    summary="Delete a task",
    status_code=204,
    response_class=Response,
    responses=errors(401, 404, 422, 429),
)
def delete_task(task_id: TaskId, user: CurrentUser, conn: Conn) -> Response:
    if not repo.delete_task(conn, user.id, task_id):
        raise _not_found(task_id)
    return Response(status_code=204)
