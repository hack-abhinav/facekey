"""
Thread-safe shared state.

    approvals = Approvals()
    a = approvals.create(snapshot, reason="unknown")      # Approval with a threading.Event
    approvals.resolve(a.id, "approved", by="Abhinav")      # from a Telegram button or YES text
    a.wait(120)                                            # -> "approved" | "denied" | "timeout"

    attempts = FailedAttempts(limit=3, window=60)
    if attempts.add():                                     # True on the 3rd failure in 60 s
        sound the alarm
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Approval:
    id: str
    snapshot: Path | None
    reason: str                       # unknown | guest_expired | outside_hours | no_liveness
    name: str | None = None           # recognised name, if any
    created: float = field(default_factory=time.time)
    decision: str | None = None       # approved | denied | timeout
    decided_by: str | None = None
    messages: list = field(default_factory=list)   # (chat_id, message_id) of the Telegram prompts
    _event: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def open(self) -> bool:
        return self.decision is None

    def wait(self, timeout: float) -> str:
        """Block until an owner decides, or `timeout` seconds pass."""
        if self._event.wait(timeout):
            return self.decision or "timeout"
        return "timeout"


class Approvals:
    """Pending visitor approvals. The first decision wins (two owners tapping)."""

    def __init__(self, keep: int = 50):
        self._lock = threading.Lock()
        self._items: dict[str, Approval] = {}
        self._keep = keep

    def create(self, snapshot: Path | None, reason: str = "unknown", name: str | None = None) -> Approval:
        a = Approval(secrets.token_hex(3), snapshot, reason, name)
        with self._lock:
            self._items[a.id] = a
            while len(self._items) > self._keep:  # forget the oldest
                self._items.pop(next(iter(self._items)))
        return a

    def get(self, approval_id: str) -> Approval | None:
        with self._lock:
            return self._items.get(approval_id)

    def latest_open(self) -> Approval | None:
        with self._lock:
            for a in reversed(list(self._items.values())):
                if a.open:
                    return a
        return None

    def any_open(self) -> bool:
        return self.latest_open() is not None

    def resolve(self, approval_id: str, decision: str, by: str | None = None) -> bool:
        """Record a decision. False if unknown id or already decided."""
        with self._lock:
            a = self._items.get(approval_id)
            if a is None or not a.open:
                return False
            a.decision, a.decided_by = decision, by
        a._event.set()
        return True

    def expire(self, approval_id: str) -> bool:
        return self.resolve(approval_id, "timeout", None)


class FailedAttempts:
    """Counts failed/unknown attempts in a sliding window."""

    def __init__(self, limit: int = 3, window: float = 60.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def add(self) -> bool:
        """Record one failure. True when this one reaches the limit (then the count resets)."""
        now = self.clock()
        with self._lock:
            self._times.append(now)
            while self._times and now - self._times[0] > self.window:
                self._times.popleft()
            if len(self._times) >= self.limit:
                self._times.clear()
                return True
            return False

    def count(self) -> int:
        now = self.clock()
        with self._lock:
            return sum(1 for t in self._times if now - t <= self.window)
