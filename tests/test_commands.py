"""WhatsApp commands against mock hardware + a temporary local DB."""

import time

import pytest

from commands import CommandHandler
from db import LocalDB

OWNER = "Abhinav"


@pytest.fixture
def db(tmp_path):
    d = LocalDB(path=tmp_path / "db.json")
    yield d
    d.close()


@pytest.fixture
def cmd(hw, door, db):
    return CommandHandler(door, hw, db)


def flush(db):
    db._writer.submit(lambda: None).result(2)  # wait for queued writes


def test_unlock_and_lock(cmd, door, db):
    assert "Unlocked" in cmd.handle("unlock", {}, OWNER)
    assert not door.is_locked
    assert "locked" in cmd.handle("lock", {}, OWNER).lower()
    assert door.is_locked
    assert "already" in cmd.handle("lock", {}, OWNER)
    flush(db)
    assert [e["result"] for e in db.recent_logs(5)] == ["locked", "unlocked"]


def test_status_reports_door_and_presence(cmd, door, hw):
    assert "LOCKED" in cmd.handle("status", {}, OWNER)
    door.unlock(5)
    assert "UNLOCKED" in cmd.handle("status", {}, OWNER)
    hw.simulate_distance(20)
    deadline = time.monotonic() + 4
    while not hw.someone_present() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "Someone is at the door" in cmd.handle("status", {}, OWNER)


def test_logs_and_today(cmd, db):
    assert "No events" in cmd.handle("logs", {}, OWNER)
    assert "Nobody" in cmd.handle("today", {}, OWNER)
    db.log_access("Abhinav", "granted", "face")
    db.log_access("Abhinav", "granted", "face")
    db.log_access("unknown", "denied", "face")
    flush(db)
    logs = cmd.handle("logs", {}, OWNER)
    assert logs.count("•") == 3 and "Abhinav" in logs
    today = cmd.handle("today", {}, OWNER)
    assert "Abhinav — granted ×2" in today and "unknown — denied" in today


def test_guests(cmd, db):
    assert "Tell me who" in cmd.handle("add_guest", {"name": "", "hours": None}, OWNER)
    assert "Ravi" in cmd.handle("add_guest", {"name": "Ravi", "hours": 5}, OWNER)
    assert db.guest_is_valid("ravi")
    assert "Ravi" in cmd.handle("list_guests", {}, OWNER)
    assert "removed" in cmd.handle("remove_guest", {"name": "ravi"}, OWNER)
    assert "no guest" in cmd.handle("remove_guest", {"name": "ravi"}, OWNER).lower()
    assert "No active guests" in cmd.handle("list_guests", {}, OWNER)


def test_expired_guest_is_not_listed(db):
    db.add_guest("Old", hours=-1)
    assert not db.guest_is_valid("Old")
    assert db.list_guests() == []
    assert len(db.list_guests(include_expired=True)) == 1


def test_unknown_and_help(cmd):
    assert "help" in cmd.handle("unknown", {}, OWNER)
    assert "status" in cmd.handle("help", {}, OWNER)
    assert "help" in cmd.handle("no_such_intent", {}, OWNER)
