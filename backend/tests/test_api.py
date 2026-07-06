import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MINESWEEPER_ZEN_DB"] = "sqlite:///./test_minesweeper_zen.db"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app

UUID = "test-device-uuid-0001"


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register(client, uuid=UUID):
    return client.post("/device/register", json={"device_uuid": uuid})


def submit(client, uuid=UUID, difficulty="easy", result="win", duration=120, **kw):
    payload = {
        "device_uuid": uuid,
        "difficulty": difficulty,
        "result": result,
        "duration_seconds": duration,
        "cells_revealed": kw.get("cells_revealed", 71),
        "mines_flagged_correctly": kw.get("mines_flagged_correctly", 10),
    }
    return client.post("/games", json=payload)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_register_is_idempotent(client):
    r1 = register(client)
    r2 = register(client)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["device_uuid"] == r2.json()["device_uuid"] == UUID
    assert r1.json()["created_at"] == r2.json()["created_at"]


def test_submit_game(client):
    register(client)
    r = submit(client)
    assert r.status_code == 201
    body = r.json()
    assert body["difficulty"] == "easy"
    assert body["result"] == "win"
    assert body["duration_seconds"] == 120
    assert body["cells_revealed"] == 71


def test_submit_registers_unknown_device(client):
    r = submit(client, uuid="brand-new-device-9999")
    assert r.status_code == 201
    stats = client.get("/games/stats/brand-new-device-9999")
    assert stats.status_code == 200
    assert stats.json()["total_games"] == 1


def test_submit_allows_null_duration(client):
    register(client)
    r = submit(client, duration=None)
    assert r.status_code == 201
    assert r.json()["duration_seconds"] is None


def test_stats_unknown_device_404(client):
    r = client.get("/games/stats/nonexistent-device")
    assert r.status_code == 404


def test_stats_aggregation(client):
    register(client)
    submit(client, difficulty="easy", result="win", duration=100)
    submit(client, difficulty="easy", result="win", duration=80)
    submit(client, difficulty="easy", result="loss", duration=30)
    submit(client, difficulty="medium", result="win", duration=300)
    submit(client, difficulty="hard", result="loss", duration=None)

    r = client.get(f"/games/stats/{UUID}")
    assert r.status_code == 200
    stats = r.json()

    assert stats["total_games"] == 5
    assert stats["total_wins"] == 3
    # Last game was a loss -> streak 0
    assert stats["current_streak"] == 0

    by_diff = {d["difficulty"]: d for d in stats["per_difficulty"]}
    assert set(by_diff) == {"easy", "medium", "hard"}
    assert by_diff["easy"]["games"] == 3
    assert by_diff["easy"]["wins"] == 2
    assert by_diff["easy"]["win_rate"] == pytest.approx(2 / 3, abs=1e-3)
    assert by_diff["easy"]["best_time_seconds"] == 80
    assert by_diff["medium"]["best_time_seconds"] == 300
    assert by_diff["hard"]["best_time_seconds"] is None
    assert by_diff["hard"]["win_rate"] == 0.0

    # 30 zero-filled days, today includes all 5 games
    days = stats["games_over_time"]
    assert len(days) == 30
    assert days[-1]["games"] == 5
    assert days[-1]["wins"] == 3
    assert all(d["games"] == 0 for d in days[:-1])


def test_current_streak_counts_trailing_wins(client):
    register(client)
    submit(client, result="loss")
    submit(client, result="win")
    submit(client, result="win", difficulty="medium")
    r = client.get(f"/games/stats/{UUID}")
    assert r.json()["current_streak"] == 2


def test_history_pagination(client):
    register(client)
    for i in range(25):
        submit(client, duration=10 + i)
    r1 = client.get(f"/games/history/{UUID}", params={"page": 1, "page_size": 20})
    r2 = client.get(f"/games/history/{UUID}", params={"page": 2, "page_size": 20})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["total"] == 25
    assert len(r1.json()["items"]) == 20
    assert len(r2.json()["items"]) == 5
    # Newest first
    assert r1.json()["items"][0]["duration_seconds"] == 34


def test_reset_stats(client):
    register(client)
    submit(client)
    submit(client, result="loss")
    r = client.delete(f"/games/{UUID}")
    assert r.status_code == 204
    stats = client.get(f"/games/stats/{UUID}").json()
    assert stats["total_games"] == 0
    assert stats["total_wins"] == 0
    assert stats["current_streak"] == 0


def test_history_unknown_device_404(client):
    r = client.get("/games/history/nope")
    assert r.status_code == 404
