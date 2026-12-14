"""Shared FastAPI dependencies."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

from fastapi import Request


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    """One autocommit connection per request, always closed afterwards."""
    conn = request.app.state.db.connect()
    try:
        yield conn
    finally:
        conn.close()
