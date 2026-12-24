"""API tests: the full HTTP surface against a temporary SQLite file, offline."""
import importlib
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    monkeypatch.setenv("HABIT_DB", str(db))
    import main
    importlib.reload(main)  # pick up the temp HABIT_DB path
    monkeypatch.setattr(main, "DB_PATH", db)
    return TestClient(main.app)


def make_habit(client, name="read 20 minutes"):
    r = client.post("/habits", json={"name": name})
    assert r.status_code == 201
    return r.json()["id"]


def test_create_list_get_habit(client):
    hid = make_habit(client)
    listing = client.get("/habits").json()["habits"]
    assert listing == [{"id": hid, "name": "read 20 minutes", "checkins": 0}]
    got = client.get(f"/habits/{hid}")
    assert got.status_code == 200
    assert got.json()["name"] == "read 20 minutes"
    assert got.json()["stats"]["total_checkins"] == 0


def test_blank_name_rejected(client):
    assert client.post("/habits", json={"name": "   "}).status_code == 422
    assert client.post("/habits", json={"name": ""}).status_code == 422


def test_unknown_habit_404(client):
    assert client.get("/habits/999").status_code == 404
    assert client.delete("/habits/999").status_code == 404
    assert client.post("/habits/999/checkins", json={"day": "2026-12-13"}).status_code == 404


def test_checkin_flow_and_stats(client):
    hid = make_habit(client)
    today = date.today()
    days = [today - timedelta(days=i) for i in (2, 1, 0)]
    for d in days:
        r = client.post(f"/habits/{hid}/checkins", json={"day": d.isoformat()})
        assert r.status_code == 201
    body = r.json()
    assert body["stats"]["current_streak"] == 3
    assert body["stats"]["longest_streak"] == 3
    s = client.get(f"/habits/{hid}/stats").json()
    assert s["total_checkins"] == 3 and s["last_7_days"] == 3


def test_duplicate_checkin_rejected(client):
    hid = make_habit(client)
    day = date.today().isoformat()
    assert client.post(f"/habits/{hid}/checkins", json={"day": day}).status_code == 201
    r = client.post(f"/habits/{hid}/checkins", json={"day": day})
    assert r.status_code == 409
    assert "already checked in" in r.json()["detail"]


def test_future_checkin_rejected(client):
    hid = make_habit(client)
    future = (date.today() + timedelta(days=1)).isoformat()
    assert client.post(f"/habits/{hid}/checkins", json={"day": future}).status_code == 422


def test_bad_date_rejected(client):
    hid = make_habit(client)
    assert client.post(f"/habits/{hid}/checkins", json={"day": "13/12/2026"}).status_code == 422


def test_delete_habit_removes_checkins(client):
    hid = make_habit(client)
    client.post(f"/habits/{hid}/checkins", json={"day": date.today().isoformat()})
    assert client.delete(f"/habits/{hid}").status_code == 204
    assert client.get(f"/habits/{hid}").status_code == 404
    assert client.get("/habits").json()["habits"] == []


def test_paginated_list_keeps_counts_and_moves_past_deleted_cursor(client):
    ids = [make_habit(client, f"habit {i}") for i in range(4)]
    assert client.post(f"/habits/{ids[1]}/checkins", json={"day": date.today().isoformat()}).status_code == 201
    first = client.get("/habits", params={"limit": 2}).json()
    assert [row["id"] for row in first["habits"]] == ids[:2]
    assert [row["checkins"] for row in first["habits"]] == [0, 1]
    assert first["next_after_id"] == ids[1]
    assert client.delete(f"/habits/{ids[1]}").status_code == 204
    last = client.get("/habits", params={"limit": 2, "after_id": first["next_after_id"]}).json()
    assert [row["id"] for row in last["habits"]] == ids[2:]
    assert last["next_after_id"] is None
    assert client.get("/habits", params={"after_id": ids[-1]}).json() == {"habits": [], "next_after_id": None}


def test_cursor_only_defaults_to_25_without_changing_legacy_response(client):
    ids = [make_habit(client, f"habit {i}") for i in range(26)]
    page = client.get("/habits?after_id=0").json()
    assert [r["id"] for r in page["habits"]] == ids[:25]
    assert page["next_after_id"] == ids[24]
    legacy = client.get("/habits").json()
    assert list(legacy) == ["habits"] and len(legacy["habits"]) == 26


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"limit": "bad"},
                                    {"after_id": -1}, {"after_id": 2**63}])
def test_invalid_page_parameters(client, params):
    assert client.get("/habits", params=params).status_code == 422


def test_calendar_defaults_to_fourteen_days_ending_today(client):
    hid = make_habit(client)
    today = date.today()
    for d in (today, today - timedelta(days=3)):
        assert client.post(f"/habits/{hid}/checkins", json={"day": d.isoformat()}).status_code == 201
    body = client.get(f"/habits/{hid}/calendar").json()
    assert body["days_total"] == 14 and len(body["days"]) == 14
    assert body["start"] == (today - timedelta(days=13)).isoformat()
    assert body["end"] == today.isoformat()
    assert body["days"][-1] == {"day": today.isoformat(), "done": True}
    assert sum(item["done"] for item in body["days"]) == body["days_done"] == 2


def test_calendar_custom_length_agrees_with_stats(client):
    hid = make_habit(client)
    today = date.today()
    for d in (today, today - timedelta(days=5), today - timedelta(days=40)):
        assert client.post(f"/habits/{hid}/checkins", json={"day": d.isoformat()}).status_code == 201
    short = client.get(f"/habits/{hid}/calendar", params={"days": 7}).json()
    long = client.get(f"/habits/{hid}/calendar", params={"days": 60}).json()
    assert short["days_done"] == 2 and long["days_done"] == 3
    assert client.get(f"/habits/{hid}/stats").json()["total_checkins"] == 3


def test_calendar_unknown_habit_404(client):
    assert client.get("/habits/999/calendar").status_code == 404


@pytest.mark.parametrize("days", [0, -1, 91, "abc", 1.5])
def test_calendar_rejects_bad_length(client, days):
    hid = make_habit(client)
    assert client.get(f"/habits/{hid}/calendar", params={"days": days}).status_code == 422
