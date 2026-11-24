"""Visitor approvals: ✅ / ❌ / timeout, no duplicate prompts, 3-strike alarm."""

import time
from pathlib import Path

import pytest

import config
from db import LocalDB
from state import Approvals, FailedAttempts
from visitors import VisitorDesk


def test_approvals_first_decision_wins():
    ap = Approvals()
    a = ap.create(None, "unknown")
    assert ap.latest_open() is a
    assert ap.resolve(a.id, "approved", "Abhinav")
    assert not ap.resolve(a.id, "denied", "Mom")  # second tap loses
    assert a.wait(0.1) == "approved" and a.decided_by == "Abhinav"
    assert ap.latest_open() is None


def test_approval_wait_times_out():
    a = Approvals().create(None)
    t0 = time.monotonic()
    assert a.wait(0.2) == "timeout"
    assert time.monotonic() - t0 >= 0.2


def test_failed_attempts_window():
    clock = [0.0]
    fa = FailedAttempts(limit=3, window=60, clock=lambda: clock[0])
    assert fa.add() is False
    clock[0] = 30
    assert fa.add() is False
    clock[0] = 100  # first two are now older than 60 s
    assert fa.add() is False
    clock[0] = 110
    assert fa.add() is False
    clock[0] = 115
    assert fa.add() is True     # 3 within 60 s -> alarm
    assert fa.count() == 0      # resets after an alarm


class FakeNotify:
    def __init__(self):
        self.sent = []

    def notify_owners_t(self, key, image_path=None, buttons=None, buttons_fn=None, **kw):
        self.sent.append((key, image_path, buttons_fn("en") if buttons_fn else None, kw))
        return []

    def notify_owners_each(self, render, image_path=None, buttons_fn=None):
        text = render("en")
        if text:
            self.sent.append(("each", image_path, None, {"text": text}))
        return []

    def keys(self):
        return [k for k, *_ in self.sent]


@pytest.fixture
def desk(hw, door, tmp_path):
    db = LocalDB(tmp_path / "db.json")
    notify = FakeNotify()
    d = VisitorDesk(hw, door, db, notify=notify, timeout=1.0,
                    describe=lambda path, lang: "A man in a blue shirt holding a parcel.")
    yield d, notify, door, db, hw
    d.stop()
    time.sleep(0.05)
    db.close()


def wait_for(cond, timeout=3):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def snap(tmp_path, name="v.jpg"):
    p = Path(tmp_path) / name
    p.write_bytes(b"\xff\xd8jpeg")
    return p


def test_visitor_approved_opens_door(desk, tmp_path):
    d, notify, door, db, _ = desk
    a = d.handle_visitor(snap(tmp_path))
    assert wait_for(lambda: "visitor_ask_unknown" in notify.keys())
    key, image, buttons, kw = notify.sent[0]
    assert image is not None and buttons[0][0][1] == f"approve:{a.id}" and buttons[0][1][1] == f"deny:{a.id}"
    assert d.decide(None, "approved", "Abhinav") == ("ok", a)
    assert wait_for(lambda: not door.is_locked)
    assert wait_for(lambda: "visitor_let_in" in notify.keys())
    db._writer.submit(lambda: None).result(2)
    e = db.recent_logs(1)[0]
    assert (e["result"], e["method"], e["approved_by"]) == ("granted", "telegram", "Abhinav")
    assert db._data["pending_approvals"][a.id]["status"] == "approved"


def test_visitor_denied_beeps_and_stays_locked(desk, tmp_path):
    d, notify, door, db, hw = desk
    a = d.handle_visitor(snap(tmp_path))
    d.decide(a.id, "denied", "Mom")
    assert wait_for(lambda: "visitor_denied" in notify.keys())
    assert door.is_locked
    assert d.decide(a.id, "approved", "Abhinav")[0] == "already"


def test_visitor_timeout(desk, tmp_path):
    d, notify, door, db, _ = desk
    d.handle_visitor(snap(tmp_path))
    assert wait_for(lambda: "visitor_timeout" in notify.keys(), timeout=4)
    assert door.is_locked
    db._writer.submit(lambda: None).result(2)
    assert db.recent_logs(1)[0]["result"] == "timeout"


def test_ai_description_sent(desk, tmp_path):
    d, notify, *_ = desk
    d.handle_visitor(snap(tmp_path))
    assert wait_for(lambda: any(k == "each" for k in notify.keys()))
    assert "parcel" in next(kw["text"] for k, _, _, kw in notify.sent if k == "each")


def test_no_second_prompt_while_one_is_open(desk, tmp_path):
    d, notify, *_ = desk
    assert d.handle_visitor(snap(tmp_path, "a.jpg")) is not None
    assert d.handle_visitor(snap(tmp_path, "b.jpg")) is None
    time.sleep(0.2)
    assert notify.keys().count("visitor_ask_unknown") == 1


def test_three_attempts_sound_alarm(desk, tmp_path, monkeypatch):
    d, notify, door, db, hw = desk
    alarms = []
    monkeypatch.setattr(hw, "alarm", lambda *a: alarms.append(1))
    for i in range(config.MAX_FAILED_ATTEMPTS):
        d.handle_visitor(snap(tmp_path, f"{i}.jpg"))
    assert alarms == [1]
    assert "alarm_attempts" in notify.keys()


def test_reasons_use_their_own_prompt(desk, tmp_path):
    d, notify, *_ = desk
    d.handle_visitor(snap(tmp_path), reason="outside_hours", name="Lakshmi")
    assert wait_for(lambda: "visitor_ask_outside_hours" in notify.keys())
    assert notify.sent[0][3]["name"] == "Lakshmi"
