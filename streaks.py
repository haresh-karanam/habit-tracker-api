"""Streak logic for the habit-tracker API: pure functions, no web or database code.

Kept separate from main.py so the date arithmetic can be unit-tested without
standing up the API, and so the interesting part is easy to find and explain.

Definitions:
- A check-in marks one calendar day as done. One per day; the API rejects
  duplicates.
- Current streak: consecutive done days ending today, or ending yesterday
  if today is not checked in yet (the day is still in progress). Anything
  older with a gap resets it to zero.
- Longest streak: the best run of consecutive done days anywhere in the
  history.
- Calendar window: the last N calendar days ending today, each marked done or
  not, for a per-day view of a habit.

Honest caveat: streaks are computed in the server's local calendar. A
check-in near midnight in another timezone lands on the server's date.
"""
from __future__ import annotations

from datetime import date, timedelta


def _sorted_days(days: list[date]) -> list[date]:
    return sorted(set(days))


def longest_streak(days: list[date]) -> int:
    """Best run of consecutive calendar days in the history."""
    best = run = 0
    prev: date | None = None
    for d in _sorted_days(days):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best


def current_streak(days: list[date], today: date | None = None) -> int:
    """Consecutive done days ending today, or yesterday if today is open."""
    today = today or date.today()
    done = set(days)
    if today in done:
        end = today
    elif today - timedelta(days=1) in done:
        end = today - timedelta(days=1)
    else:
        return 0
    streak = 0
    while end in done:
        streak += 1
        end -= timedelta(days=1)
    return streak


def stats(days: list[date], today: date | None = None) -> dict:
    """The numbers the API reports for one habit."""
    today = today or date.today()
    week_ago = today - timedelta(days=6)
    return {
        "total_checkins": len(set(days)),
        "current_streak": current_streak(days, today),
        "longest_streak": longest_streak(days),
        "last_7_days": sum(1 for d in set(days) if week_ago <= d <= today),
    }


def calendar_window(days: list[date], today: date | None = None, length: int = 14) -> dict:
    """The last `length` calendar days ending today, each marked done or not.

    Oldest day first. Check-ins outside the window (older, or in the future)
    are ignored, and duplicate check-ins count once.
    """
    if length < 1:
        raise ValueError("length must be at least 1")
    today = today or date.today()
    done = set(days)
    start = today - timedelta(days=length - 1)
    window = []
    for offset in range(length):
        day = start + timedelta(days=offset)
        window.append({"day": day.isoformat(), "done": day in done})
    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "days_total": length,
        "days_done": sum(1 for item in window if item["done"]),
        "days": window,
    }
