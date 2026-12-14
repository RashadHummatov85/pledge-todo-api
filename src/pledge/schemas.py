"""Request and response models. These also define the OpenAPI schemas."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskState(StrEnum):
    """Lifecycle of a task. See ``domain.TRANSITIONS`` for the allowed moves."""

    todo = "todo"
    doing = "doing"
    done = "done"
    dropped = "dropped"


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise ValueError("must not be blank")
    return value


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- users ----------


class UserCreate(StrictModel):
    name: str = Field(min_length=1, max_length=40, examples=["Aysel"])

    _clean = field_validator("name")(_clean_text)


class User(BaseModel):
    id: str
    name: str
    created_at: datetime


class UserCreated(User):
    api_key: str = Field(
        description="Shown only once. Send it in the X-API-Key header.",
        examples=["plg_8xQm1v0bN6..."],
    )


# ---------- tasks ----------


class TaskCreate(StrictModel):
    title: str = Field(min_length=1, max_length=120, examples=["cold shower"])
    notes: str | None = Field(default=None, max_length=1000)
    due_date: date | None = Field(
        default=None,
        description="Calendar date. Cannot be more than one day in the past.",
    )

    _clean = field_validator("title")(_clean_text)


class TaskUpdate(StrictModel):
    """Partial update. Send only the fields to change; ``null`` clears notes or due_date."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    due_date: date | None = None
    state: TaskState | None = None

    _clean = field_validator("title")(_clean_text)


class Task(BaseModel):
    id: str
    title: str
    notes: str | None
    state: TaskState
    due_date: date | None
    overdue: bool = Field(description="True when due_date has passed and the task is still open.")
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class TaskPage(BaseModel):
    items: list[Task]
    total: int
    limit: int
    offset: int


# ---------- health and errors ----------


class Health(BaseModel):
    status: str = Field(examples=["ok"])
    version: str
    database: str = Field(examples=["ok"])


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    status: int
    code: str = Field(examples=["task_not_found"])
    message: str
    request_id: str | None = None
    details: list[ErrorDetail] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
