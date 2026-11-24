"""
Executes owner intents (from Telegram) against the door and the database.

    handler.handle(intent, args, sender, language) -> reply text   (sender = owner's name)

Kept separate from Flask so it can be unit-tested with mock hardware.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime

from db import describe_days, now, parse_time
from hardware import Door, Hardware
from messages import t

log = logging.getLogger("commands")

MAX_GUEST_HOURS = 24 * 30
DEFAULT_GUEST_HOURS = 24


def fmt_time(value, ref: datetime | None = None) -> str:
    dt = parse_time(value)
    ref = ref or now()
    return dt.strftime("%H:%M") if dt.date() == ref.date() else dt.strftime("%d %b %H:%M")


def fmt_event(e: dict) -> str:
    who = e.get("name") or "unknown"
    return f"{fmt_time(e['time'])} · {who} · {e.get('result', '?')} ({e.get('method', '?')})"


class CommandHandler:
    def __init__(self, door: Door, hw: Hardware, db, enroller=None, visitors=None):
        self.door = door
        self.hw = hw
        self.db = db
        # fn(name, sender, lang) -> reply; set by main.py to FaceWatcher.request_enroll
        self.enroller = enroller
        # visitors.VisitorDesk: YES / NO answers to a visitor waiting at the door
        self.visitors = visitors

    def handle(self, intent: str, args: dict | None, sender: str, language: str = "en") -> str:
        args = args or {}
        fn = getattr(self, f"_do_{intent}", None)
        if fn is None:
            return t("unknown", language)
        log.info("command %s %s from %s [%s]", intent, args or "", sender, language)
        try:
            return fn(args, sender, language)
        except Exception:
            log.exception("command %s failed", intent)
            return t("error", language)

    # --- door ---------------------------------------------------------------------

    def _do_status(self, args, sender, lang):
        if self.door.is_locked:
            lines = [t("status_locked", lang)]
        else:
            lines = [t("status_unlocked", lang, secs=round(self.door.seconds_left()))]
        if self.hw.someone_present():
            lines.append(t("presence_yes", lang, cm=round(self.hw.distance_cm())))
        else:
            lines.append(t("presence_no", lang))
        pending = self.visitors.approvals.latest_open() if self.visitors else None
        if pending is not None:
            lines.append(t("status_visitor_waiting", lang))
        recent = self.db.recent_logs(1)
        if recent:
            lines.append(t("last_event", lang, event=fmt_event(recent[0])))
        return "\n".join(lines)

    def _do_unlock(self, args, sender, lang):
        secs = self.door.unlock(method="telegram", who=sender)
        self.db.log_access("owner", "unlocked", "telegram", by=sender)
        return t("unlocked", lang, secs=round(secs))

    def _do_lock(self, args, sender, lang):
        was_locked = self.door.is_locked
        self.door.lock(method="telegram", who=sender)
        if was_locked:
            return t("already_locked", lang)
        self.db.log_access("owner", "locked", "telegram", by=sender)
        return t("locked", lang)

    # --- history --------------------------------------------------------------------

    def _do_logs(self, args, sender, lang):
        events = self.db.recent_logs(5)
        if not events:
            return t("logs_empty", lang)
        return "\n".join([t("logs_header", lang, n=len(events))] + [f"• {fmt_event(e)}" for e in events])

    def _do_today(self, args, sender, lang):
        midnight = now().replace(hour=0, minute=0, second=0, microsecond=0)
        events = self.db.logs_since(midnight)
        if not events:
            return t("today_empty", lang)
        counts = Counter((e.get("name") or "unknown", e.get("result", "?")) for e in events)
        lines = [t("today_header", lang, n=len(events))]
        for (name, result), n in counts.most_common():
            lines.append(f"• {name} — {result}" + (f" ×{n}" if n > 1 else ""))
        return "\n".join(lines)

    # --- guests ---------------------------------------------------------------------

    def _do_add_guest(self, args, sender, lang):
        name = (args.get("name") or "").strip()
        if not name:
            return t("guest_need_name", lang)
        hours = args.get("hours") or DEFAULT_GUEST_HOURS
        hours = max(0.25, min(float(hours), MAX_GUEST_HOURS))
        expires = self.db.add_guest(name, hours, added_by=sender)
        fmt = "%a %d %b, %H:%M" if lang == "en" else "%d/%m, %H:%M"
        return t("guest_added", lang, name=name, until=expires.strftime(fmt))

    def _do_remove_guest(self, args, sender, lang):
        name = (args.get("name") or "").strip()
        if not name:
            return t("guest_need_name", lang)
        if self.db.remove_guest(name):
            return t("guest_removed", lang, name=name)
        return t("guest_not_found", lang, name=name)

    def _do_list_guests(self, args, sender, lang):
        guests = self.db.list_guests()
        if not guests:
            return t("guests_empty", lang)
        lines = [t("guests_header", lang)]
        lines += [t("guest_line", lang, name=g["name"], until=fmt_time(g["expires_at"])) for g in guests]
        return "\n".join(lines)

    # --- visitor approval / enrolment (Phases 4-5) -------------------------------------

    def _do_approve(self, args, sender, lang):
        return self._answer_visitor("approved", sender, lang)

    def _do_deny(self, args, sender, lang):
        return self._answer_visitor("denied", sender, lang)

    def _answer_visitor(self, decision, sender, lang):
        if self.visitors is None:
            return t("no_pending", lang)
        status, a = self.visitors.decide(None, decision, sender)
        if status == "none":
            return t("no_pending", lang)
        if status == "already":
            return t("visitor_already", lang, decision=a.decision)
        return t("decision_ack_approve" if decision == "approved" else "decision_ack_deny", lang)

    # --- recurring access ------------------------------------------------------------------

    def _do_schedule_set(self, args, sender, lang):
        if not args.get("name"):
            return t("schedule_usage", lang)
        sched = self.db.set_schedule(args["name"], args["days"], args["start"], args["end"],
                                     added_by=sender)
        return t("schedule_set", lang, name=sched["name"], days=describe_days(sched["days"]),
                 start=sched["start"], end=sched["end"])

    def _do_schedule_remove(self, args, sender, lang):
        name = (args.get("name") or "").strip()
        if not name:
            return t("schedule_usage", lang)
        if self.db.remove_schedule(name):
            return t("schedule_removed", lang, name=name)
        return t("schedule_not_found", lang, name=name)

    def _do_schedule_list(self, args, sender, lang):
        items = self.db.list_schedules()
        if not items:
            return t("schedules_empty", lang)
        return "\n".join([t("schedules_header", lang)] + [
            t("schedule_line", lang, name=x["name"], days=describe_days(x["days"]),
              start=x["start"], end=x["end"]) for x in items])

    def _do_enroll(self, args, sender, lang):
        name = (args.get("name") or "").strip()
        if not name:
            return t("enroll_need_name", lang)
        if self.enroller is None:
            return t("enroll_unavailable", lang)
        return self.enroller(name, sender, lang)

    def _do_help(self, args, sender, lang):
        return t("help", lang)

    def _do_unknown(self, args, sender, lang):
        return t("unknown", lang)
