"""Blink / head-turn liveness, and recurring access (schedules)."""

import time
from datetime import datetime

import numpy as np

import config
from camera import FakeCamera
from commands import CommandHandler
from db import LocalDB, describe_days, parse_days, parse_time_of_day, schedule_allows
from liveness import BlinkDetector, TurnDetector, eye_aspect_ratio, mean_ear, yaw_ratio
from recognizer import Face
from watcher import FaceWatcher


def eye(openness):
    """6 eye points: width 10, height 10*openness."""
    h = 10 * openness / 2
    return [(0, 0), (3, -h), (7, -h), (10, 0), (7, h), (3, h)]


def test_eye_aspect_ratio():
    assert abs(eye_aspect_ratio(eye(0.6)) - 0.6) < 1e-9
    assert mean_ear({"left_eye": eye(0.3), "right_eye": eye(0.1)}) == 0.2
    assert mean_ear({"left_eye": eye(0.3)}) is None


def test_blink_needs_open_shut_open():
    b = BlinkDetector(closed=0.2, opened=0.25)
    assert not any(b.update(x) for x in [0.1, 0.1, 0.12])      # shut from the start: no
    assert not any(b.update(x) for x in [0.3, 0.31, 0.15])     # open, then shut...
    assert b.update(0.3)                                       # ...and open again: blink!


def test_photo_never_blinks():
    b = BlinkDetector(closed=0.2, opened=0.25)
    assert not any(b.update(0.3) for _ in range(50))


def test_head_turn():
    t = TurnDetector(needed=0.18)
    assert not any(t.update(x) for x in [0.0, 0.05, -0.05])
    assert t.update(0.15)  # range -0.05 .. 0.15 = 0.20
    lm = {"left_eye": [(0, 0)] * 6, "right_eye": [(10, 0)] * 6, "nose_tip": [(7, 5)]}
    assert abs(yaw_ratio(lm) - 0.2) < 1e-9


# --- liveness inside the watcher ---------------------------------------------------------

class OneFaceRecognizer:
    class Store:
        def reload_if_changed(self):
            return False

    def __init__(self):
        self.store = self.Store()

    def recognize(self, f, scale=None):
        return [Face("Abhinav", 0.3, (5, 40, 40, 5), np.zeros(128))]

    def detect(self, f, scale=None, jitters=1, upsample=1):
        return [((5, 40, 40, 5), np.zeros(128))]

    def match(self, enc):
        return "Abhinav", 0.3


class ScriptedLiveness:
    enabled, prompt = True, "please blink"

    def __init__(self, passes_on):
        self.passes_on, self.n = passes_on, 0

    def feed(self, frame, box):
        self.n += 1
        return self.passes_on is not None and self.n >= self.passes_on


def run_watcher(hw, door, db, liveness, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIVENESS", "blink")
    monkeypatch.setattr(config, "LIVENESS_SECONDS", 0.6)
    monkeypatch.setattr(config, "CAMERA_ACTIVE_SECONDS", 2)
    monkeypatch.setattr(config, "MAX_FPS", 50)
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snaps")
    seen = []
    w = FaceWatcher(hw, door, db, OneFaceRecognizer(),
                    camera_factory=lambda: FakeCamera([np.zeros((48, 64, 3), np.uint8)]),
                    on_visitor=lambda snap, frame, reason, name: seen.append((reason, name)),
                    liveness_factory=lambda: liveness)
    w.start()
    w.wake()
    end = time.monotonic() + 3
    while time.monotonic() < end and door.is_locked and not seen:
        time.sleep(0.02)
    w.stop()
    return seen


def test_blink_passes_then_unlocks(hw, door, tmp_path, monkeypatch):
    db = LocalDB(tmp_path / "db.json")
    seen = run_watcher(hw, door, db, ScriptedLiveness(passes_on=3), monkeypatch, tmp_path)
    assert not door.is_locked and seen == []
    db.close()


def test_no_blink_goes_to_owner(hw, door, tmp_path, monkeypatch):
    db = LocalDB(tmp_path / "db.json")
    seen = run_watcher(hw, door, db, ScriptedLiveness(passes_on=None), monkeypatch, tmp_path)
    assert door.is_locked and seen == [("no_liveness", "Abhinav")]
    db.close()


def test_outside_hours_goes_to_owner_without_liveness(hw, door, tmp_path, monkeypatch):
    db = LocalDB(tmp_path / "db.json")
    now = datetime.now()
    other_day = (now.weekday() + 3) % 7
    db.set_schedule("Abhinav", [other_day], "08:00", "10:00")
    seen = run_watcher(hw, door, db, ScriptedLiveness(passes_on=1), monkeypatch, tmp_path)
    assert door.is_locked and seen == [("outside_hours", "Abhinav")]
    db.close()


# --- schedules -------------------------------------------------------------------------------

def test_parse_and_describe():
    assert parse_days("mon-sat") == [0, 1, 2, 3, 4, 5]
    assert parse_days("weekends") == [5, 6]
    assert parse_days("fri-mon") == [0, 4, 5, 6]
    assert parse_time_of_day("6:30pm") == "18:30" and parse_time_of_day("12am") == "00:00"
    assert describe_days([0, 1, 2, 3, 4, 5]) == "Mon-Sat" and describe_days(list(range(7))) == "every day"


def test_schedule_window_and_overnight():
    s = {"days": [0, 1, 2, 3, 4, 5], "start": "08:00", "end": "10:00"}
    assert schedule_allows(s, datetime(2026, 11, 24, 9, 0))       # Tue 09:00
    assert not schedule_allows(s, datetime(2026, 11, 24, 10, 0))  # end is exclusive
    assert not schedule_allows(s, datetime(2026, 11, 29, 9, 0))   # Sunday
    n = {"days": [4], "start": "22:00", "end": "06:00"}
    assert schedule_allows(n, datetime(2026, 11, 28, 5, 0))       # Sat 05:00 belongs to Fri night


def test_access_for_with_schedule(tmp_path):
    db = LocalDB(tmp_path / "db.json")
    db.set_schedule("Lakshmi", [0, 1, 2, 3, 4, 5], "08:00", "10:00")
    assert db.access_for("Lakshmi", datetime(2026, 11, 24, 9, 0)) == "scheduled"
    assert db.access_for("lakshmi", datetime(2026, 11, 24, 18, 0)) == "outside_hours"
    db.add_guest("Lakshmi", 2)  # a guest pass overrides the timetable
    assert db.access_for("Lakshmi", datetime(2026, 11, 24, 18, 0)) == "guest"
    db.close()


def test_schedule_commands(hw, door, tmp_path):
    db = LocalDB(tmp_path / "db.json")
    h = CommandHandler(door, hw, db)
    r = h.handle("schedule_set", {"name": "Lakshmi", "days": [0, 1, 2, 3, 4, 5],
                                  "start": "08:00", "end": "10:00"}, "Abhinav")
    assert "Lakshmi" in r and "Mon-Sat" in r
    assert "Lakshmi: Mon-Sat, 08:00–10:00" in h.handle("schedule_list", {}, "Abhinav")
    assert "removed" in h.handle("schedule_remove", {"name": "lakshmi"}, "Abhinav")
    assert "No recurring" in h.handle("schedule_list", {}, "Abhinav")
    assert "/schedule" in h.handle("schedule_set", {}, "Abhinav")
    db.close()
