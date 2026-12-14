"""Data access. Every task query is scoped to one owner (per-user access)."""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from .schemas import TaskState


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def utc_today() -> date:
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class UserRow:
    id: str
    name: str
    created_at: datetime


# ---------- users ----------


def create_user(conn: sqlite3.Connection, name: str, key_hash: str) -> UserRow:
    """Insert a user with the hash of their API key."""
    user = UserRow(id=str(uuid.uuid4()), name=name, created_at=utc_now())
    conn.execute(
        "INSERT INTO users (id, name, key_hash, created_at) VALUES (?, ?, ?, ?)",
        (user.id, user.name, key_hash, user.created_at.isoformat()),
    )
    return user


def find_user_by_key_hash(conn: sqlite3.Connection, key_hash: str) -> UserRow | None:
    row = conn.execute(
        "SELECT id, name, created_at FROM users WHERE key_hash = ?", (key_hash,)
    ).fetchone()
    if row is None:
        return None
    return UserRow(
        id=row["id"], name=row["name"], created_at=datetime.fromisoformat(row["created_at"])
    )


# ---------- tasks ----------

_TASK_COLUMNS = "id, title, notes, state, due_date, created_at, updated_at, completed_at"


def _task_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def create_task(
    conn: sqlite3.Connection,
    owner_id: str,
    title: str,
    notes: str | None,
    due_date: date | None,
) -> dict[str, Any]:
    now = utc_now().isoformat()
    task_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO tasks (id, owner_id, title, notes, state, due_date, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'todo', ?, ?, ?)",
        (task_id, owner_id, title, notes, due_date.isoformat() if due_date else None, now, now),
    )
    task = get_task(conn, owner_id, task_id)
    assert task is not None
    return task


def get_task(conn: sqlite3.Connection, owner_id: str, task_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT {_TASK_COLUMNS} FROM tasks WHERE id = ? AND owner_id = ?",
        (task_id, owner_id),
    ).fetchone()
    return _task_dict(row) if row else None


def list_tasks(
    conn: sqlite3.Connection,
    owner_id: str,
    *,
    states: list[TaskState] | None = None,
    due_before: date | None = None,
    due_after: date | None = None,
    overdue_on: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Return one page of the owner's tasks and the total number that match."""
    where = ["owner_id = ?"]
    params: list[Any] = [owner_id]
    if states:
        where.append(f"state IN ({', '.join('?' for _ in states)})")
        params.extend(s.value for s in states)
    if due_before:
        where.append("due_date IS NOT NULL AND due_date <= ?")
        params.append(due_before.isoformat())
    if due_after:
        where.append("due_date IS NOT NULL AND due_date >= ?")
        params.append(due_after.isoformat())
    if overdue_on:
        where.append("due_date IS NOT NULL AND due_date < ? AND state IN ('todo', 'doing')")
        params.append(overdue_on.isoformat())
    clause = " AND ".join(where)

    total = conn.execute(f"SELECT COUNT(*) FROM tasks WHERE {clause}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {_TASK_COLUMNS} FROM tasks WHERE {clause}"
        " ORDER BY due_date IS NULL, due_date, created_at"
        " LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return [_task_dict(r) for r in rows], total


def update_task(
    conn: sqlite3.Connection, owner_id: str, task_id: str, changes: dict[str, Any]
) -> dict[str, Any] | None:
    """Apply already-validated column changes and return the updated task."""
    if changes:
        changes = {**changes, "updated_at": utc_now().isoformat()}
        assignments = ", ".join(f"{column} = ?" for column in changes)
        conn.execute(
            f"UPDATE tasks SET {assignments} WHERE id = ? AND owner_id = ?",
            [*changes.values(), task_id, owner_id],
        )
    return get_task(conn, owner_id, task_id)


def delete_task(conn: sqlite3.Connection, owner_id: str, task_id: str) -> bool:
    cursor = conn.execute("DELETE FROM tasks WHERE id = ? AND owner_id = ?", (task_id, owner_id))
    return cursor.rowcount > 0
