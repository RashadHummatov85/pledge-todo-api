"""Fill a local database with ~7 weeks of demo history for one user.

Only for local demos and screenshots: it writes past completion dates
directly, which the API itself never allows.

Usage: python scripts/seed_demo.py <db_path> <user_name>
"""

from __future__ import annotations

import random
import sqlite3
import sys
import uuid
from datetime import UTC, datetime, time, timedelta

HABITS = ["cold shower", "read 10 pages", "no phone before 9", "walk 30 min", "stretch", "journal"]


def main(db_path: str, name: str) -> None:
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT id FROM users WHERE name = ? ORDER BY created_at DESC", (name,)
    ).fetchone()
    if row is None:
        sys.exit(f"no user named {name!r} in {db_path}")
    owner = row[0]
    rng = random.Random(7)  # deterministic demo data, not security-relevant  # noqa: S311
    today = datetime.now(UTC).date()
    rows = []
    for back in range(1, 46):
        day = today - timedelta(days=back)
        for _ in range(rng.choice([0, 0, 1, 1, 2, 3])):
            done_at = datetime.combine(day, time(rng.randint(7, 21), rng.randint(0, 59)), UTC)
            stamp = done_at.isoformat()
            rows.append(
                (
                    str(uuid.uuid4()),
                    owner,
                    rng.choice(HABITS),
                    "done",
                    day.isoformat(),
                    stamp,
                    stamp,
                    stamp,
                )
            )
    for title, state in [("call grandma", "dropped"), ("learn 5 words", "dropped")]:
        stamp = datetime.now(UTC).isoformat()
        rows.append((str(uuid.uuid4()), owner, title, state, None, stamp, stamp, None))
    conn.executemany(
        "INSERT INTO tasks (id, owner_id, title, state, due_date, created_at, updated_at,"
        " completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    print(f"added {len(rows)} demo tasks for {name}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
