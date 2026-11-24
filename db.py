"""
Storage: access_logs, users, guests, pending_approvals.

    db = get_db()

* LocalDB  - JSON file (data/local_db.json). Always used for reads, so status,
             logs and guest checks are instant and keep working offline.
* CloudDB  - LocalDB + every write mirrored to Firestore in the background
             (same collection names). Chosen when FIREBASE_KEY_PATH points at a
             service-account key; if Firebase can't start, FaceKey falls back to
             LocalDB and says so.

All writes happen on background threads, so the camera, door and Telegram bot
never wait for the disk or the network.

Firestore layout
    access_logs/<auto>        time, name ("unknown" if not recognised), result, method, snapshot
    users/<name-lowercase>    name, role (resident|guest|scheduled), samples, added_at
    guests/<name-lowercase>   name, expires_at, added_by, added_at
    schedules/<name-lowercase> name, days [0=Mon..6=Sun], start "HH:MM", end "HH:MM"
    pending_approvals/<id>    visitor approval state (Phase 5)
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta

import config

log = logging.getLogger("db")

MAX_LOGS = 5000  # keep the JSON file small


def now() -> datetime:
    return datetime.now().astimezone()


def parse_time(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.astimezone()
    return datetime.fromisoformat(value)


DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def schedule_allows(sched: dict, when: datetime) -> bool:
    """Inside the weekly window? Handles overnight windows like 22:00-06:00."""
    start, end = _minutes(sched["start"]), _minutes(sched["end"])
    t, day = when.hour * 60 + when.minute, when.weekday()
    if start <= end:
        return day in sched["days"] and start <= t < end
    # overnight: the part after midnight belongs to the previous day's window
    return (day in sched["days"] and t >= start) or (((day - 1) % 7) in sched["days"] and t < end)


def describe_days(days: list[int]) -> str:
    days = sorted(set(days))
    if days == list(range(7)):
        return "every day"
    if days == list(range(5)):
        return "Mon-Fri"
    if len(days) > 2 and days == list(range(days[0], days[-1] + 1)):
        return f"{DAY_NAMES[days[0]].title()}-{DAY_NAMES[days[-1]].title()}"
    return ", ".join(DAY_NAMES[d].title() for d in days)


def parse_days(spec: str) -> list[int]:
    """"mon-sat", "mon,wed,fri", "weekdays", "weekends", "daily" -> [0..6]."""
    spec = spec.strip().lower().replace(" ", "")
    named = {"daily": range(7), "everyday": range(7), "all": range(7),
             "weekdays": range(5), "weekends": (5, 6), "weekend": (5, 6)}
    if spec in named:
        return list(named[spec])
    out: set[int] = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            i, j = DAY_NAMES.index(a[:3]), DAY_NAMES.index(b[:3])
            out.update(range(i, j + 1) if i <= j else list(range(i, 7)) + list(range(j + 1)))
        elif part:
            out.add(DAY_NAMES.index(part[:3]))
    if not out:
        raise ValueError("no days")
    return sorted(out)


def parse_time_of_day(text: str) -> str:
    """"8", "8am", "08:30", "6:30pm", "18" -> "HH:MM"."""
    t = text.strip().lower().replace(".", ":")
    pm, am = t.endswith("pm"), t.endswith("am")
    t = t.removesuffix("pm").removesuffix("am")
    h, _, m = t.partition(":")
    hour, minute = int(h), int(m or 0)
    if pm and hour < 12:
        hour += 12
    if am and hour == 12:
        hour = 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(text)
    return f"{hour:02d}:{minute:02d}"


class LocalDB:
    backend = "local-json"

    def __init__(self, path=None):
        self.path = path or config.LOCAL_DB_FILE
        self._lock = threading.RLock()
        self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="db-writer")
        self._data = {"access_logs": [], "users": {}, "guests": {}, "pending_approvals": {},
                      "schedules": {}}
        self._mtime = 0.0
        self._sync()

    def _sync(self) -> None:
        """Re-read the file if another process (enroll.py) changed it. Caller holds the lock
        (or is __init__). One stat() call, so cheap enough to do on every access."""
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            return
        if mtime == self._mtime:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                self._data.update(json.load(f))
            self._mtime = mtime
        except (OSError, json.JSONDecodeError):
            log.exception("could not read %s", self.path)

    # Subclasses mirror writes elsewhere (Firestore). op: add | set | delete
    def _mirror(self, op: str, collection: str, doc_id: str | None, data: dict | None) -> None:
        pass

    # --- access logs ----------------------------------------------------------------------

    def log_access(self, name: str, result: str, method: str,
                   snapshot: str | None = None, **extra) -> Future:
        """Non-blocking. name = person or "unknown"; result = granted / denied / unlocked /
        locked / ...; method = face | telegram | button | guest | keyboard."""
        entry = {"time": now().isoformat(timespec="seconds"), "name": name,
                 "result": result, "method": method, "snapshot": snapshot, **extra}
        log.info("LOG %s | %s | %s%s", name, result, method, f" | {snapshot}" if snapshot else "")
        try:
            return self._writer.submit(self._append_log, entry)
        except RuntimeError:  # database already closed (shutting down)
            log.warning("database closed — not logged: %s %s", name, result)
            done: Future = Future()
            done.set_result(None)
            return done

    def _append_log(self, entry: dict) -> None:
        with self._lock:
            self._sync()
            logs = self._data["access_logs"]
            logs.append(entry)
            del logs[:-MAX_LOGS]
            self._save()
        self._mirror("add", "access_logs", None, entry)

    def recent_logs(self, limit: int = 5) -> list[dict]:
        with self._lock:
            self._sync()
            return list(reversed(self._data["access_logs"][-limit:]))

    def logs_since(self, since: datetime) -> list[dict]:
        with self._lock:
            self._sync()
            return [e for e in self._data["access_logs"] if parse_time(e["time"]) >= since]

    # --- users (enrolled people) -------------------------------------------------------------

    def add_user(self, name: str, role: str = "resident", **fields) -> dict:
        user = {"name": name, "role": role, "added_at": now().isoformat(timespec="seconds"), **fields}
        with self._lock:
            self._sync()
            self._data["users"][name.lower()] = user
            self._save()
        self._mirror("set", "users", name.lower(), user)
        return user

    def get_user(self, name: str) -> dict | None:
        with self._lock:
            self._sync()
            return self._data["users"].get(name.lower())

    def remove_user(self, name: str) -> bool:
        with self._lock:
            self._sync()
            found = self._data["users"].pop(name.lower(), None) is not None
            if found:
                self._save()
        if found:
            self._mirror("delete", "users", name.lower(), None)
        return found

    def list_users(self) -> list[dict]:
        with self._lock:
            self._sync()
            return list(self._data["users"].values())

    # --- guests -----------------------------------------------------------------------------------

    def add_guest(self, name: str, hours: float, added_by: str | None = None) -> datetime:
        expires = now() + timedelta(hours=hours)
        guest = {"name": name, "expires_at": expires.isoformat(timespec="seconds"),
                 "added_by": added_by, "added_at": now().isoformat(timespec="seconds")}
        with self._lock:
            self._sync()
            self._data["guests"][name.lower()] = guest
            self._save()
        self._mirror("set", "guests", name.lower(), guest)
        return expires

    def get_guest(self, name: str) -> dict | None:
        with self._lock:
            self._sync()
            return self._data["guests"].get(name.lower())

    def remove_guest(self, name: str) -> bool:
        with self._lock:
            self._sync()
            found = self._data["guests"].pop(name.lower(), None) is not None
            if found:
                self._save()
        if found:
            self._mirror("delete", "guests", name.lower(), None)
        return found

    def list_guests(self, include_expired: bool = False) -> list[dict]:
        t = now()
        with self._lock:
            self._sync()
            guests = list(self._data["guests"].values())
        if not include_expired:
            guests = [g for g in guests if parse_time(g["expires_at"]) > t]
        return sorted(guests, key=lambda g: g["expires_at"])

    def guest_is_valid(self, name: str) -> bool:
        g = self.get_guest(name)
        return bool(g) and parse_time(g["expires_at"]) > now()

    def access_for(self, name: str, when: datetime | None = None) -> str:
        """Can this recognised person come in right now?
        -> "resident" | "guest" (valid pass) | "scheduled" (inside their hours)
           | "expired" (guest without a valid pass) | "outside_hours" (scheduled, wrong time)"""
        sched = self.get_schedule(name)
        if sched is not None:
            if self.guest_is_valid(name):  # a guest pass overrides the timetable
                return "guest"
            return "scheduled" if schedule_allows(sched, when or now()) else "outside_hours"
        user = self.get_user(name) or {}
        is_guest = user.get("role") == "guest" or (not user and self.get_guest(name) is not None)
        if not is_guest:
            return "resident"
        return "guest" if self.guest_is_valid(name) else "expired"

    # --- recurring access ("maid Mon-Sat 8-10 am") ------------------------------------------

    def set_schedule(self, name: str, days: list[int], start: str, end: str,
                     added_by: str | None = None) -> dict:
        sched = {"name": name, "days": sorted(set(days)), "start": start, "end": end,
                 "added_by": added_by, "added_at": now().isoformat(timespec="seconds")}
        with self._lock:
            self._sync()
            self._data["schedules"][name.lower()] = sched
            self._save()
        self._mirror("set", "schedules", name.lower(), sched)
        return sched

    def get_schedule(self, name: str) -> dict | None:
        with self._lock:
            self._sync()
            return self._data.get("schedules", {}).get(name.lower())

    def remove_schedule(self, name: str) -> bool:
        with self._lock:
            self._sync()
            found = self._data.get("schedules", {}).pop(name.lower(), None) is not None
            if found:
                self._save()
        if found:
            self._mirror("delete", "schedules", name.lower(), None)
        return found

    def list_schedules(self) -> list[dict]:
        with self._lock:
            self._sync()
            return sorted(self._data.get("schedules", {}).values(), key=lambda x: x["name"].lower())

    # --- pending approvals (Phase 5) ------------------------------------------------------

    def save_pending(self, pending_id: str, data: dict) -> None:
        with self._lock:
            self._sync()
            self._data["pending_approvals"][pending_id] = data
            self._save()
        self._mirror("set", "pending_approvals", pending_id, data)

    def update_pending(self, pending_id: str, **fields) -> None:
        with self._lock:
            self._sync()
            doc = self._data["pending_approvals"].setdefault(pending_id, {})
            doc.update(fields)
            snapshot = dict(doc)
            self._save()
        self._mirror("set", "pending_approvals", pending_id, snapshot)

    # --- internals -----------------------------------------------------------------------------

    def _save(self) -> None:
        config.ensure_dirs()
        tmp = f"{self.path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)  # atomic: never a half-written file
        self._mtime = os.path.getmtime(self.path)

    def close(self) -> None:
        self._writer.shutdown(wait=True)


# ======================================================================================
# Firestore mirror
# ======================================================================================

_TIME_FIELDS = ("time", "expires_at", "added_at", "created_at", "decided_at")


def _for_firestore(data: dict) -> dict:
    """ISO strings -> datetime so Firestore stores real timestamps (sortable in the console)."""
    out = {}
    for k, v in data.items():
        if k in _TIME_FIELDS and isinstance(v, str):
            try:
                v = parse_time(v)
            except ValueError:
                pass
        out[k] = v
    return out


class CloudDB(LocalDB):
    backend = "firestore + local"

    def __init__(self, path=None, client=None, key_path: str | None = None):
        super().__init__(path)
        self.fs = client or self._connect(key_path or config.FIREBASE_KEY_PATH)
        self._cloud = ThreadPoolExecutor(max_workers=2, thread_name_prefix="firestore")
        self.failures = 0

    @staticmethod
    def _connect(key_path: str):
        import firebase_admin
        from firebase_admin import credentials, firestore

        cred = credentials.Certificate(key_path)
        try:
            app = firebase_admin.get_app("facekey")
        except ValueError:
            app = firebase_admin.initialize_app(cred, name="facekey")
        return firestore.client(app)

    def _mirror(self, op, collection, doc_id, data) -> None:
        try:
            self._cloud.submit(self._write, op, collection, doc_id, data)
        except RuntimeError:  # shutting down
            pass

    def _write(self, op, collection, doc_id, data) -> None:
        for attempt in range(3):
            try:
                col = self.fs.collection(collection)
                if op == "add":
                    col.add(_for_firestore(data))
                elif op == "set":
                    col.document(doc_id).set(_for_firestore(data))
                elif op == "delete":
                    col.document(doc_id).delete()
                return
            except Exception as e:  # noqa: BLE001
                if attempt == 2:
                    self.failures += 1
                    log.error("Firestore %s %s failed (kept locally): %s", op, collection, str(e)[:200])
                    return
                time.sleep(2 * (attempt + 1))

    def check(self) -> bool:
        """One small read to prove the key and database work (startup log)."""
        try:
            list(self.fs.collection("access_logs").limit(1).stream())
            return True
        except Exception as e:  # noqa: BLE001
            log.error("Firestore not reachable: %s", str(e)[:300])
            return False

    def close(self) -> None:
        super().close()
        self._cloud.shutdown(wait=True)


def get_db():
    key = config.FIREBASE_KEY_PATH
    if key:
        path = key if os.path.isabs(key) else str(config.BASE_DIR / key)
        if not os.path.exists(path):
            log.warning("FIREBASE_KEY_PATH=%s not found — using local JSON only", key)
        else:
            try:
                db = CloudDB(key_path=path)
                log.info("Storage: %s (%s)", db.backend, db.path)
                threading.Thread(target=db.check, name="firestore-check", daemon=True).start()
                return db
            except Exception as e:  # noqa: BLE001
                log.error("Firebase failed to start (%s) — using local JSON only", str(e)[:200])
    db = LocalDB()
    log.info("Storage: %s (%s)", db.backend, db.path)
    return db
