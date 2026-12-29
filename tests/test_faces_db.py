"""FaceStore/Recognizer matching (real face_recognition maths on synthetic encodings),
access rules, cross-process DB sync, and the Firestore mirror (fake client)."""

from datetime import datetime

import numpy as np

import db as dbmod
from commands import CommandHandler
from db import CloudDB, LocalDB
from recognizer import FaceStore, Recognizer


def vec(seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=128)
    return v / np.linalg.norm(v)


def test_face_store_roundtrip(tmp_path):
    path = tmp_path / "enc.json"
    s = FaceStore(path)
    assert s.add("Abhinav", [vec(1), vec(2)]) == 2
    assert s.add("abhinav", [vec(3)]) == 3  # same person, any case
    s2 = FaceStore(path)
    assert s2.names() == ["Abhinav"] and s2.count("ABHINAV") == 3
    assert s2.remove("Abhinav") and s2.names() == []


def test_store_notices_changes_from_other_process(tmp_path):
    path = tmp_path / "enc.json"
    a, b = FaceStore(path), FaceStore(path)
    a.add("Ravi", [vec(5)])
    assert b.reload_if_changed() and b.names() == ["Ravi"]


def test_recognizer_matching(tmp_path):
    s = FaceStore(tmp_path / "enc.json")
    abhinav = vec(10)
    s.add("Abhinav", [abhinav])
    s.add("Ravi", [vec(20)])
    r = Recognizer(s, tolerance=0.5)
    name, dist = r.match(abhinav + 0.01 * vec(99))  # same face, slightly different
    assert name == "Abhinav" and dist < 0.5
    name, dist = r.match(vec(30))  # a stranger
    assert name is None and dist > 0.5


def test_recognizer_finds_no_face_in_blank_frame(tmp_path):
    r = Recognizer(FaceStore(tmp_path / "enc.json"))
    assert r.recognize(np.zeros((240, 320, 3), dtype=np.uint8)) == []


def test_access_rules(tmp_path):
    d = LocalDB(tmp_path / "db.json")
    assert d.access_for("Abhinav") == "resident"          # enrolled, no guest record
    d.add_user("Ravi", role="guest")
    assert d.access_for("Ravi") == "expired"              # guest without a pass
    d.add_guest("Ravi", hours=1)
    assert d.access_for("ravi") == "guest"
    d.remove_guest("Ravi")
    assert d.access_for("Ravi") == "expired"              # pass removed -> no access
    d.add_guest("Old", hours=-1)
    assert d.access_for("Old") == "expired"               # pass record but no user record
    d.add_user("Mom", role="resident")
    d.add_guest("Mom", hours=-1)
    assert d.access_for("Mom") == "resident"              # residents keep access
    d.close()


def test_db_sees_writes_from_another_process(tmp_path):
    a, b = LocalDB(tmp_path / "db.json"), LocalDB(tmp_path / "db.json")
    a.add_user("Priya", role="guest")
    assert b.get_user("priya")["role"] == "guest"
    b.add_guest("Priya", 2)          # b writes on top of a's change, not over it
    assert a.get_user("Priya") is not None and a.guest_is_valid("Priya")
    a.close()
    b.close()


class FakeFirestore:
    def __init__(self):
        self.ops = []

    def collection(self, name):
        fs = self

        class Doc:
            def __init__(self, doc_id):
                self.doc_id = doc_id

            def set(self, data):
                fs.ops.append(("set", name, self.doc_id, data))

            def delete(self):
                fs.ops.append(("delete", name, self.doc_id, None))

        class Col:
            def add(self, data):
                fs.ops.append(("add", name, None, data))

            def document(self, doc_id):
                return Doc(doc_id)

        return Col()


def test_cloud_db_mirrors_to_firestore(tmp_path):
    fs = FakeFirestore()
    d = CloudDB(path=tmp_path / "db.json", client=fs)
    d.log_access("Abhinav", "granted", "face", "snap.jpg").result(2)
    d.add_guest("Ravi", 2)
    d.remove_guest("Ravi")
    d.close()  # waits for the background mirror
    kinds = [(op, col, doc) for op, col, doc, _ in fs.ops]
    assert ("add", "access_logs", None) in kinds
    assert ("set", "guests", "ravi") in kinds and ("delete", "guests", "ravi") in kinds
    log_doc = next(data for op, col, _, data in fs.ops if col == "access_logs")
    assert isinstance(log_doc["time"], datetime)          # real Firestore timestamp
    assert log_doc["snapshot"] == "snap.jpg"
    assert d.recent_logs(1)[0]["name"] == "Abhinav"        # reads stay local


def test_get_db_falls_back_without_key(monkeypatch, tmp_path):
    monkeypatch.setattr(dbmod.config, "FIREBASE_KEY_PATH", str(tmp_path / "missing.json"))
    monkeypatch.setattr(dbmod.config, "LOCAL_DB_FILE", tmp_path / "db.json")
    d = dbmod.get_db()
    assert type(d) is LocalDB
    d.close()


def test_enroll_command(hw, door, tmp_path):
    d = LocalDB(tmp_path / "db.json")
    h = CommandHandler(door, hw, d)
    assert "camera" in h.handle("enroll", {"name": "Priya"}, "Abhinav")      # no watcher
    h.enroller = lambda name, sender, lang: f"enrolling {name} for {sender}"
    assert h.handle("enroll", {"name": "Priya"}, "Abhinav") == "enrolling Priya for Abhinav"
    d.close()


def test_recognize_retries_at_a_larger_scale(tmp_path, monkeypatch):
    import config

    r = Recognizer(FaceStore(str(tmp_path / "enc.json")))
    calls = []

    def fake_detect(frame, scale=None, jitters=1, upsample=1):
        calls.append((scale, upsample))
        return [((10, 50, 50, 10), np.zeros(128))] if scale == 0.8 else []

    monkeypatch.setattr(r, "detect", fake_detect)
    monkeypatch.setattr(config, "DETECT_RETRY_SCALE", 0.8)
    monkeypatch.setattr(config, "DETECT_UPSAMPLE", 0)
    faces = r.recognize(np.zeros((480, 640, 3), np.uint8))
    assert len(faces) == 1 and calls == [(None, 0), (0.8, 0)]
    monkeypatch.setattr(config, "DETECT_RETRY_SCALE", 0)
    calls.clear()
    assert r.recognize(np.zeros((480, 640, 3), np.uint8)) == [] and calls == [(None, 0)]
