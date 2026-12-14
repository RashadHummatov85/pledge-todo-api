"""Business rules for tasks that do not depend on HTTP or storage."""

from __future__ import annotations

from datetime import date, timedelta

from .schemas import TaskState

TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    TaskState.todo: frozenset({TaskState.doing, TaskState.done, TaskState.dropped}),
    TaskState.doing: frozenset({TaskState.todo, TaskState.done, TaskState.dropped}),
    TaskState.done: frozenset({TaskState.todo}),
    TaskState.dropped: frozenset({TaskState.todo}),
}

OPEN_STATES = (TaskState.todo, TaskState.doing)

# A client a few hours behind UTC may still be on "yesterday".
DUE_DATE_GRACE = timedelta(days=1)


def can_transition(current: TaskState, target: TaskState) -> bool:
    """Return True if a task may move from ``current`` to ``target``.

    Staying in the same state is always allowed, so repeated requests are safe.
    """
    return current == target or target in TRANSITIONS[current]


def due_date_allowed(due: date, today: date) -> bool:
    """A new due date may not lie further in the past than the grace period."""
    return due >= today - DUE_DATE_GRACE


def is_overdue(state: TaskState, due: date | None, today: date) -> bool:
    """An open task whose due date is before today is overdue."""
    return due is not None and state in OPEN_STATES and due < today
