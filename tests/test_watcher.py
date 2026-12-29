"""Sensor -> camera -> recognition -> door, with a fake camera and a fake recognizer.

Frames are tiny numpy images whose first pixel says who is in them:
0 = nobody, 1 = Abhinav (resident), 2 = a stranger, 3 = Ravi (guest)."""

import time

import numpy as np
import pytest

import config
from camera import CameraError, FakeCamera
from db import LocalDB
from recognizer import Face
from watcher import FaceWatcher

NOBODY, ABHINAV, STRANGER, RAVI = 0, 1, 2, 3
NAMES = {ABHINAV: "Abhinav", RAVI: "Ravi"}


def frame(code):
    f = np.zeros((48, 64, 3), dtype=np.uint8)
    f[0, 0, 0] = code
    return f


class FakeStore:
    def __init__(self):
        self.added = {}

    def reload_if_changed(self):
        return False

    def add(self, name, encs):
        self.added.setdefault(name, []).extend(encs)
        return len(self.added[name])


class FakeRecognizer:
    def __init__(self):
        self.store = FakeStore()

    def _enc(self, code):
        return np.full(128, float(code))

    def recognize(self, f, scale=None):
        code = int(f[0, 0, 0])
        if code == NOBODY:
            return []
        return [Face(NAMES.get(code), 0.3 if code in NAMES else 0.8, (5, 40, 40, 5), self._enc(code))]

    def detect(self, f, scale=None, jitters=1, upsample=1):
        code = int(f[0, 0, 0])
        return [] if code == NOBODY else [((5, 40, 40, 5), self._enc(code))]

    def match(self, enc):
        code = int(enc[0])
        return (NAMES.get(code), 0.3) if code in NAMES else (None, 0.8)


class FakeNotify:
    def __init__(self):
        self.sent = []

    def notify_owners_t(self, key, image_path=None, buttons=None, **kw):
        self.sent.append((key, image_path, kw))


@pytest.fixture(autouse=True)
def fast(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LIVENESS", "off")  # liveness has its own tests
    monkeypatch.setattr(config, "CAMERA_ACTIVE_SECONDS", 1.5)
    monkeypatch.setattr(config, "MAX_FPS", 50)
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snaps")
    monkeypatch.setattr(config, "FACES_DIR", tmp_path / "faces")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)


@pytest.fixture
def env(hw, door, tmp_path):
    db = LocalDB(path=tmp_path / "db.json")
    notify = FakeNotify()
    made = []

    def start(frames, camera=None):
        cam = camera or FakeCamera([frame(c) for c in frames])
        made.append(cam)
        w = FaceWatcher(hw, door, db, FakeRecognizer(), camera_factory=lambda: cam, notify=notify)
        w.start()
        return w, cam

    yield start, db, notify, door, hw
    db.close()


def wait(cond, timeout=4):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def flush(db):
    db._writer.submit(lambda: None).result(2)


def test_known_resident_unlocks(env):
    start, db, notify, door, _ = env
    w, cam = start([NOBODY, ABHINAV, ABHINAV])
    w.wake()
    assert wait(lambda: not door.is_locked)
    flush(db)
    e = db.recent_logs(1)[0]
    assert (e["name"], e["result"], e["method"]) == ("Abhinav", "granted", "face")
    assert e["snapshot"].endswith(".jpg")
    assert ("known_entered", None, {"name": "Abhinav"}) in notify.sent
    assert wait(lambda: not cam.is_open)  # camera closes after a decision
    w.stop()


def test_one_frame_is_not_enough(env):
    start, db, notify, door, _ = env
    w, cam = start([ABHINAV, NOBODY])  # seen once, then gone
    w.wake()
    assert wait(lambda: w.sessions == 1 and not cam.is_open, timeout=4)
    assert door.is_locked
    w.stop()


def test_unknown_visitor_snapshot_and_alert(env):
    start, db, notify, door, _ = env
    w, _ = start([STRANGER, STRANGER, STRANGER])
    w.wake()
    assert wait(lambda: any(k == "unknown_visitor" for k, _, _ in notify.sent))
    key, image, _ = next(n for n in notify.sent if n[0] == "unknown_visitor")
    assert image is not None and image.exists()
    flush(db)
    assert db.recent_logs(1)[0]["result"] == "unrecognized"
    assert door.is_locked
    w.stop()


def test_valid_guest_unlocks(env):
    start, db, notify, door, _ = env
    db.add_user("Ravi", role="guest")
    db.add_guest("Ravi", hours=2)
    w, _ = start([RAVI, RAVI])
    w.wake()
    assert wait(lambda: not door.is_locked)
    flush(db)
    assert db.recent_logs(1)[0]["method"] == "guest"
    w.stop()


def test_expired_guest_stays_locked(env):
    start, db, notify, door, hw = env
    db.add_user("Ravi", role="guest")
    db.add_guest("Ravi", hours=-1)
    w, _ = start([RAVI, RAVI])
    w.wake()
    assert wait(lambda: any(k == "guest_expired_denied" for k, _, _ in notify.sent))
    assert door.is_locked
    flush(db)
    assert db.recent_logs(1)[0]["result"] == "denied"
    w.stop()


def test_cooldown_after_decision(env):
    start, db, notify, door, _ = env
    w, _ = start([ABHINAV, ABHINAV])
    w.wake()
    assert wait(lambda: not door.is_locked)
    assert w.wake() is False  # ignored while they walk in
    w.stop()


def test_enroll_from_telegram(env):
    start, db, notify, door, _ = env
    w, _ = start([NOBODY] + [STRANGER] * 30)
    reply = w.request_enroll("Priya", "Abhinav", "en")
    assert "Priya" in reply
    w.wake()
    assert wait(lambda: any(k.startswith("enroll_done") for k, _, _ in notify.sent), timeout=6)
    key, photo, kw = next(n for n in notify.sent if n[0].startswith("enroll_done"))
    assert key == "enroll_done_resident" and kw == {"name": "Priya", "n": config.ENROLL_SAMPLES}
    assert photo is not None and photo.exists()
    assert len(w.recognizer.store.added["Priya"]) == config.ENROLL_SAMPLES
    assert db.get_user("Priya")["role"] == "resident"
    assert door.is_locked  # enrolling never opens the door
    w.stop()


def test_enroll_guest_role_when_guest_pass_exists(env):
    start, db, notify, door, _ = env
    db.add_guest("Priya", hours=3)
    w, _ = start([STRANGER] * 30)
    w.request_enroll("Priya", "Abhinav")
    w.wake()
    assert wait(lambda: any(k == "enroll_done_guest" for k, _, _ in notify.sent), timeout=6)
    assert db.get_user("Priya")["role"] == "guest"
    w.stop()


def test_enroll_refuses_face_of_someone_else(env):
    start, db, notify, door, _ = env
    w, _ = start([ABHINAV] * 10)
    w.request_enroll("Priya", "Abhinav")
    w.wake()
    assert wait(lambda: any(k == "enroll_duplicate" for k, _, _ in notify.sent))
    assert notify.sent[-1][2] == {"name": "Priya", "other": "Abhinav"}
    assert "Priya" not in w.recognizer.store.added
    w.stop()


def test_enroll_expires(env, monkeypatch):
    start, db, notify, door, _ = env
    monkeypatch.setattr(config, "ENROLL_TIMEOUT_MINUTES", 0.01)  # 0.6 s
    w, _ = start([NOBODY])
    w.request_enroll("Priya", "Abhinav")
    assert wait(lambda: any(k == "enroll_expired" for k, _, _ in notify.sent), timeout=4)
    w.stop()


def test_camera_error_does_not_crash(env):
    start, db, notify, door, _ = env

    class Broken(FakeCamera):
        def open(self):
            raise CameraError("no camera")

    w, _ = start([], camera=Broken([]))
    w.wake()
    time.sleep(0.3)
    assert w.is_alive() and door.is_locked
    w.stop()
