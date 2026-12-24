"""Unit tests for the streak arithmetic: pure functions, no web or database."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import streaks


def days_ago(n, start=0):
    return [date.today() - timedelta(days=start + i) for i in range(n)]


def test_longest_streak_picks_best_run():
    days = days_ago(3, start=10) + days_ago(5, start=2)  # run of 3, gap, run of 5
    assert streaks.longest_streak(days) == 5


def test_longest_streak_deduplicates_double_checkins():
    today = date.today()
    assert streaks.longest_streak([today, today, today - timedelta(days=1)]) == 2


def test_current_streak_ends_today():
    assert streaks.current_streak(days_ago(4)) == 4


def test_current_streak_allows_today_still_open():
    assert streaks.current_streak(days_ago(3, start=1)) == 3


def test_current_streak_gap_resets_to_zero():
    assert streaks.current_streak(days_ago(2, start=3)) == 0


def test_current_streak_empty_and_single_old_day():
    assert streaks.current_streak([]) == 0
    assert streaks.current_streak([date.today()]) == 1


def test_stats_bundle():
    today = date.today()
    days = days_ago(2) + days_ago(4, start=10)
    s = streaks.stats(days, today)
    assert s["total_checkins"] == 6
    assert s["current_streak"] == 2
    assert s["longest_streak"] == 4
    assert s["last_7_days"] == 2


def test_calendar_window_marks_the_last_days_in_order():
    today = date.today()
    cal = streaks.calendar_window([today, today - timedelta(days=2)], today, length=3)
    assert cal["start"] == (today - timedelta(days=2)).isoformat()
    assert cal["end"] == today.isoformat()
    assert [item["day"] for item in cal["days"]] == [
        (today - timedelta(days=2)).isoformat(),
        (today - timedelta(days=1)).isoformat(),
        today.isoformat(),
    ]
    assert [item["done"] for item in cal["days"]] == [True, False, True]
    assert cal["days_total"] == 3 and cal["days_done"] == 2


def test_calendar_window_ignores_days_outside_it_and_double_checkins():
    today = date.today()
    days = [today - timedelta(days=10), today + timedelta(days=1), today, today]
    cal = streaks.calendar_window(days, today, length=7)
    assert cal["days_done"] == 1
    assert cal["days"][-1] == {"day": today.isoformat(), "done": True}
    assert len(cal["days"]) == 7


def test_calendar_window_single_day_and_rejects_empty_length():
    today = date.today()
    cal = streaks.calendar_window([today], today, length=1)
    assert cal["days"] == [{"day": today.isoformat(), "done": True}]
    assert cal["start"] == cal["end"] == today.isoformat()
    with pytest.raises(ValueError):
        streaks.calendar_window([today], today, length=0)
