"""habit-tracker-api: a small REST API for daily habits, built with FastAPI and SQLite.

Create habits, check in once per day, and read streak statistics and a
per-day calendar view per habit.
Storage is a single SQLite file (path from the HABIT_DB environment variable,
default habits.db), so it runs fully offline with no external services.

Run it:  uvicorn main:app --reload
Then open http://127.0.0.1:8000/docs for the interactive API page.

Design notes: the date arithmetic lives in streaks.py as pure functions so it
is unit-tested without the web layer. Validation is split deliberately: the
request bodies are checked by pydantic (name must be non-blank), and the
rules that need state or the calendar (duplicate check-in, future date,
unknown habit) return 409/422/404 from the handlers. One check-in per habit
per day is also enforced by a UNIQUE constraint, so a racing double submit
cannot create two.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

import streaks

DB_PATH = Path(os.environ.get("HABIT_DB", "habits.db"))

app = FastAPI(title="habit-tracker-api", version="1.0.0")


def get_db() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS habits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        created_on TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS checkins (
        habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
        day TEXT NOT NULL,
        UNIQUE(habit_id, day))""")
    return db


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class CheckinIn(BaseModel):
    day: date  # ISO format, e.g. 2026-12-14


def _habit_or_404(db: sqlite3.Connection, habit_id: int) -> sqlite3.Row:
    row = db.execute("SELECT id, name, created_on FROM habits WHERE id = ?", (habit_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="habit not found")
    return row


def _days(db: sqlite3.Connection, habit_id: int) -> list[date]:
    rows = db.execute("SELECT day FROM checkins WHERE habit_id = ?", (habit_id,)).fetchall()
    return [date.fromisoformat(r["day"]) for r in rows]


@app.post("/habits", status_code=201)
def create_habit(body: HabitIn):
    with get_db() as db:
        cur = db.execute("INSERT INTO habits (name, created_on) VALUES (?, ?)",
                         (body.name, date.today().isoformat()))
        return {"id": cur.lastrowid, "name": body.name}


@app.get("/habits")
def list_habits(limit: int | None = Query(default=None, ge=1, le=100),
                after_id: int | None = Query(default=None, ge=0, le=2**63 - 1)):
    paged = limit is not None or after_id is not None
    size = limit if limit is not None else 25
    with get_db() as db:
        if paged:
            # Pick a bounded page before counting check-ins. The extra row
            # tells us whether to return another cursor, even across ID gaps.
            rows = db.execute("""SELECT h.id, h.name,
                             (SELECT COUNT(*) FROM checkins c WHERE c.habit_id = h.id) AS checkins
                             FROM habits h WHERE h.id > ? ORDER BY h.id LIMIT ?""",
                              (after_id or 0, size + 1)).fetchall()
            return {"habits": [dict(r) for r in rows[:size]],
                    "next_after_id": rows[size - 1]["id"] if len(rows) > size else None}
        rows = db.execute("""SELECT h.id, h.name, COUNT(c.day) AS checkins
                             FROM habits h LEFT JOIN checkins c ON c.habit_id = h.id
                             GROUP BY h.id ORDER BY h.id""").fetchall()
        return {"habits": [dict(r) for r in rows]}


@app.get("/habits/{habit_id}")
def get_habit(habit_id: int):
    with get_db() as db:
        row = _habit_or_404(db, habit_id)
        return {"id": row["id"], "name": row["name"], "created_on": row["created_on"],
                "stats": streaks.stats(_days(db, habit_id))}


@app.delete("/habits/{habit_id}", status_code=204)
def delete_habit(habit_id: int):
    with get_db() as db:
        _habit_or_404(db, habit_id)
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("DELETE FROM habits WHERE id = ?", (habit_id,))


@app.post("/habits/{habit_id}/checkins", status_code=201)
def check_in(habit_id: int, body: CheckinIn):
    if body.day > date.today():
        raise HTTPException(status_code=422, detail="cannot check in to a future date")
    with get_db() as db:
        _habit_or_404(db, habit_id)
        try:
            db.execute("INSERT INTO checkins (habit_id, day) VALUES (?, ?)",
                       (habit_id, body.day.isoformat()))
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="already checked in on that day")
        return {"habit_id": habit_id, "day": body.day.isoformat(),
                "stats": streaks.stats(_days(db, habit_id))}


@app.get("/habits/{habit_id}/stats")
def habit_stats(habit_id: int):
    with get_db() as db:
        _habit_or_404(db, habit_id)
        return streaks.stats(_days(db, habit_id))


@app.get("/habits/{habit_id}/calendar")
def habit_calendar(habit_id: int, days: int = Query(default=14, ge=1, le=90)):
    """The last `days` calendar days for this habit, oldest first."""
    with get_db() as db:
        _habit_or_404(db, habit_id)
        return streaks.calendar_window(_days(db, habit_id), length=days)
