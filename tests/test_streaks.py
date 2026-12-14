"""Unit tests for the streak arithmetic: pure functions, no web or database."""
import sys
from datetime import date, timedelta
from pathlib import Path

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
