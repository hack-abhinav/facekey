"""
Visitors the camera can't simply let in, and the owner decides.

    unknown face / guest pass expired / outside allowed hours / failed the blink check
        -> photo to every owner with [✅ Let in] [❌ Deny]   (or reply YES / NO / ಹೌದು / नहीं…)
        -> AI one-line description of the photo, if enabled
        -> wait up to APPROVAL_TIMEOUT_SECONDS (2 min)
              ✅  -> unlock 10 s, log granted/telegram
              ❌  -> deny beeps, log denied
              no answer -> deny beeps, log timeout
    3 failed/unknown attempts within 1 minute -> buzzer alarm + alert with the photo

handle_visitor() is called from the camera thread and returns at once; the
waiting happens on a separate thread per visitor.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import config
from db import now
from messages import t
from state import Approval, Approvals, FailedAttempts

log = logging.getLogger("visitors")

ASK_KEYS = {
    "unknown": "visitor_ask_unknown",
    "guest_expired": "visitor_ask_guest_expired",
    "outside_hours": "visitor_ask_outside_hours",
    "no_liveness": "visitor_ask_no_liveness",
}


class VisitorDesk:
    def __init__(self, hw, door, db, notify=None, approvals: Approvals | None = None,
                 attempts: FailedAttempts | None = None, describe=None, timeout: float | None = None):
        self.hw, self.door, self.db = hw, door, db
        self.notify = notify        # TelegramBot (or a fake in tests)
        self.approvals = approvals or Approvals()
        self.attempts = attempts or FailedAttempts(config.MAX_FAILED_ATTEMPTS,
                                                   config.FAILED_ATTEMPTS_WINDOW_SECONDS)
        self.describe = describe    # fn(image_path, lang) -> str | None   (AI vision)
        self.timeout = config.APPROVAL_TIMEOUT_SECONDS if timeout is None else timeout

    def stop(self) -> None:
        """Shutting down: end every waiting visitor quietly (the door just stays locked)."""
        while (a := self.approvals.latest_open()) is not None:
            self.approvals.resolve(a.id, "cancelled", None)

    # --- from the camera thread -------------------------------------------------------------

    def handle_visitor(self, snapshot: Path, frame=None, reason: str = "unknown",
                       name: str | None = None) -> Approval | None:
        if self.attempts.add():
            self._alarm(snapshot)
        current = self.approvals.latest_open()
        if current is not None:  # owners are already deciding: don't ask twice
            log.info("visitor again while request %s is open — not asking twice", current.id)
            self.db.log_access(name or "unknown", "waiting", "face", snapshot.name, reason=reason)
            return None
        a = self.approvals.create(snapshot, reason, name)
        self.db.save_pending(a.id, {"status": "pending", "reason": reason, "name": name or "unknown",
                                    "snapshot": snapshot.name,
                                    "created_at": now().isoformat(timespec="seconds")})
        threading.Thread(target=self._flow, args=(a,), name=f"visitor-{a.id}", daemon=True).start()
        return a

    # --- from Telegram (buttons or YES/NO text) -------------------------------------------------

    def decide(self, approval_id: str | None, decision: str, by: str) -> tuple[str, Approval | None]:
        """-> ("ok" | "none" | "already", approval)."""
        a = self.approvals.get(approval_id) if approval_id else self.approvals.latest_open()
        if a is None:
            return "none", None
        if not self.approvals.resolve(a.id, decision, by):
            return "already", a
        log.info("visitor %s %s by %s", a.id, decision, by)
        return "ok", a

    # --- the waiting thread ------------------------------------------------------------------

    def _flow(self, a: Approval) -> None:
        minutes = f"{self.timeout / 60:g}"
        sent = self._notify(ASK_KEYS.get(a.reason, "visitor_ask_unknown"), a.snapshot,
                            buttons_fn=lambda lang: [[(t("btn_let_in", lang), f"approve:{a.id}"),
                                                      (t("btn_deny", lang), f"deny:{a.id}")]],
                            name=a.name or "", time=time.strftime("%H:%M"), minutes=minutes)
        threading.Thread(target=self._collect_message_ids, args=(a, sent), daemon=True).start()
        if self.describe is not None and config.DESCRIBE_VISITORS:
            threading.Thread(target=self._describe, args=(a,), daemon=True).start()

        decision = a.wait(self.timeout)
        if decision == "cancelled":  # FaceKey is shutting down
            return
        if decision == "timeout":
            self.approvals.expire(a.id)
        snap = a.snapshot.name if a.snapshot else None
        who = a.name or "unknown"
        if decision == "approved":
            secs = self.door.unlock(method="telegram", who=a.decided_by)
            self.db.log_access(who, "granted", "telegram", snap, approved_by=a.decided_by, reason=a.reason)
            self._notify("visitor_let_in", by=a.decided_by or "owner", secs=round(secs))
        elif decision == "denied":
            self.hw.beep_deny()
            self.db.log_access(who, "denied", "telegram", snap, denied_by=a.decided_by, reason=a.reason)
            self._notify("visitor_denied", by=a.decided_by or "owner")
        else:
            self.hw.beep_deny()
            self.db.log_access(who, "timeout", "face", snap, reason=a.reason)
            self._notify("visitor_timeout", minutes=minutes)
        self.db.update_pending(a.id, status=a.decision, decided_by=a.decided_by,
                               decided_at=now().isoformat(timespec="seconds"))
        self._clear_buttons(a)

    def _collect_message_ids(self, a: Approval, futures) -> None:
        for f in futures or []:
            try:
                msg = f.result(timeout=30)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(msg, dict) and "message_id" in msg:
                a.messages.append((msg["chat"]["id"], msg["message_id"]))
        if not a.open:  # decided before the ids arrived
            self._clear_buttons(a)

    def _clear_buttons(self, a: Approval) -> None:
        clear = getattr(self.notify, "clear_buttons", None)
        if clear is None:
            return
        for chat_id, message_id in list(a.messages):
            clear(chat_id, message_id)

    def _describe(self, a: Approval) -> None:
        if a.snapshot is None:
            return
        cache: dict[str, str | None] = {}

        def render(lang: str) -> str | None:
            if lang not in cache:
                cache[lang] = self.describe(a.snapshot, lang)
            return t("visitor_description", lang, text=cache[lang]) if cache[lang] else None

        each = getattr(self.notify, "notify_owners_each", None)
        if each is not None:
            each(render)

    def _alarm(self, snapshot: Path | None) -> None:
        n = config.MAX_FAILED_ATTEMPTS
        log.warning("ALARM: %d failed attempts within %gs", n, config.FAILED_ATTEMPTS_WINDOW_SECONDS)
        self.hw.alarm()
        self.db.log_access("unknown", "alarm", "face", snapshot.name if snapshot else None)
        self._notify("alarm_attempts", snapshot, n=n,
                     seconds=f"{config.FAILED_ATTEMPTS_WINDOW_SECONDS:g}")

    def _notify(self, key: str, image=None, buttons_fn=None, **kw):
        if self.notify is None:
            return []
        return self.notify.notify_owners_t(key, image_path=image, buttons_fn=buttons_fn, **kw) or []
