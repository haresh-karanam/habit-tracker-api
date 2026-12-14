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
