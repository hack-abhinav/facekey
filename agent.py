"""
AI assistant with tools, for owner requests that aren't a single fixed command:

    "send me a photo of the door", "who's outside? describe them",
    "how many times did Ravi come this week?", "was the door opened after 10 pm?",
    "the maid Lakshmi can come Mon-Sat 8 to 10 am", "make Ravi a guest till 6 pm and enroll him"

The model (Groq gpt-oss / OpenAI) chooses tools; FaceKey runs them and the model
answers in the owner's language. Safety:
  * unlocking only through request_unlock(), which sends a ✅/❌ button: the owner taps
  * every action goes through the same door / database code as the fixed commands
  * if the AI is down, the fixed commands still work
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import timedelta

import ai
import config
from db import describe_days, now, parse_days, parse_time, parse_time_of_day
from messages import t

log = logging.getLogger("agent")

LANG_NAMES = {"en": "English", "kn": "Kannada (ಕನ್ನಡ script)", "hi": "Hindi (देवनागरी script)"}
MAX_ROUNDS = 5


def _fn(name: str, description: str, properties: dict | None = None, required: list | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {}, "required": required or []}}}


TOOLS = [
    _fn("get_status", "Door lock state, whether someone is at the door, pending visitor, people and guests."),
    _fn("take_photo", "Take a photo with the door camera NOW and send it to the owner. Says whose faces "
        "are visible. Set describe=true to also get an AI description of the person(s).",
        {"describe": {"type": "boolean"}}),
    _fn("get_access_logs", "Access log entries (who came, granted/denied, method) for the last N days.",
        {"days": {"type": "number", "description": "how many days back, default 1"},
         "name": {"type": "string", "description": "only this person (optional)"}}),
    _fn("request_unlock", "Ask the owner to confirm unlocking with a button. This is the ONLY way to "
        "unlock. Use only when the owner clearly asks to open/unlock the door.",
        {"seconds": {"type": "number", "description": "only if the owner says how long; "
                     "leave it out to use the normal 10 s"}}),
    _fn("lock_door", "Lock the door now."),
    _fn("add_guest", "Give someone temporary guest access for some hours.",
        {"name": {"type": "string"}, "hours": {"type": "number"}}, ["name", "hours"]),
    _fn("remove_guest", "Remove a guest pass.", {"name": {"type": "string"}}, ["name"]),
    _fn("set_schedule", "Recurring weekly access, e.g. a maid Mon-Sat 08:00-10:00. Her face opens the "
        "door only inside these hours.",
        {"name": {"type": "string"},
         "days": {"type": "string", "description": "e.g. 'mon-sat', 'mon,wed,fri', 'weekdays', 'daily'"},
         "start": {"type": "string", "description": "24h HH:MM"},
         "end": {"type": "string", "description": "24h HH:MM"}}, ["name", "days", "start", "end"]),
    _fn("remove_schedule", "Remove someone's recurring access.", {"name": {"type": "string"}}, ["name"]),
    _fn("enroll_person", "Start enrolling a new face: the person must stand at the door camera soon.",
        {"name": {"type": "string"}}, ["name"]),
    _fn("answer_visitor", "Let in or deny the visitor currently waiting at the door.",
        {"decision": {"type": "string", "enum": ["approve", "deny"]}}, ["decision"]),
]

SYSTEM = """You are FaceKey, the assistant of a smart face-recognition door lock (a college project
for SDG 11). You talk to the home owner, {owner}, on Telegram. Now: {now}.
Use the tools to act or look things up; never invent facts, names or numbers.
- To open the door call request_unlock (the owner then taps a button). Never unlock for negative,
  hypothetical or unclear messages.
- Names: use English spelling ("ರವಿ" -> "Ravi").
- After tools, answer in 1-3 short sentences, plain text, no tables, no markdown headings.
- Reply ONLY in {language}."""


@dataclass
class AgentContext:
    hw: object
    door: object
    db: object
    watcher: object = None
    desk: object = None     # visitors.VisitorDesk
    bot: object = None      # bot.TelegramBot


class Agent:
    def __init__(self, ctx: AgentContext):
        self.ctx = ctx

    @staticmethod
    def enabled() -> bool:
        return config.AI_ENABLED and bool(config.AI_AGENT_MODELS)

    def run(self, text: str, chat_id: int, owner: str, lang: str = "en") -> str:
        """Answer one owner message. Never raises."""
        if not self.enabled():
            return t("assistant_unavailable", lang)
        messages = [
            {"role": "system", "content": SYSTEM.format(
                owner=owner, now=now().strftime("%A %d %b %Y, %H:%M"),
                language=LANG_NAMES.get(lang, "English"))},
            {"role": "user", "content": text[:800]},
        ]
        try:
            client, model = ai._get_client(), ai._pick_model("agent")
            for _ in range(MAX_ROUNDS):
                kwargs = {"model": model, "messages": messages, "tools": TOOLS,
                          "tool_choice": "auto", "max_completion_tokens": 1200}
                if "gpt-oss" in model:
                    kwargs["reasoning_effort"] = "low"
                msg = client.chat.completions.create(**kwargs).choices[0].message
                calls = msg.tool_calls or []
                if not calls:
                    return (msg.content or "").strip() or t("unknown", lang)
                messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.function.name, "arguments": c.function.arguments or "{}"}}
                    for c in calls]})
                for c in calls:
                    result = self.call(c.function.name, c.function.arguments, chat_id, owner, lang)
                    log.info("tool %s(%s) -> %s", c.function.name, (c.function.arguments or "")[:80],
                             json.dumps(result, ensure_ascii=False)[:120])
                    messages.append({"role": "tool", "tool_call_id": c.id,
                                     "content": json.dumps(result, ensure_ascii=False, default=str)})
            return t("unknown", lang)
        except Exception as e:  # noqa: BLE001
            log.warning("assistant failed: %s", ai._explain(e))
            return t("assistant_unavailable", lang)

    # --- tools ---------------------------------------------------------------------------------

    def call(self, name: str, arguments: str | dict | None, chat_id: int, owner: str, lang: str) -> dict:
        try:
            args = arguments if isinstance(arguments, dict) else json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return {"error": "arguments were not valid JSON"}
        fn = getattr(self, f"tool_{name}", None)
        if fn is None:
            return {"error": f"no tool {name}"}
        try:
            return fn(args, chat_id, owner, lang)
        except Exception as e:
            log.exception("tool %s failed", name)
            return {"error": str(e)[:200]}

    def tool_get_status(self, a, chat_id, owner, lang):
        c = self.ctx
        pending = c.desk.approvals.latest_open() if c.desk else None
        store = c.watcher.recognizer.store if c.watcher else None
        return {
            "door": "locked" if c.door.is_locked else f"unlocked, re-locks in {round(c.door.seconds_left())} s",
            "someone_at_door": c.hw.someone_present(),
            "distance_cm": c.hw.distance_cm(),
            "camera_on": bool(c.watcher and c.watcher.camera_on),
            "visitor_waiting_for_answer": ({"reason": pending.reason, "name": pending.name}
                                           if pending else None),
            "enrolled_people": [{"name": u["name"], "role": u.get("role", "resident")}
                                for u in c.db.list_users()] or (store.names() if store else []),
            "active_guests": [{"name": g["name"], "until": g["expires_at"]} for g in c.db.list_guests()],
            "schedules": [{"name": s["name"], "days": describe_days(s["days"]),
                           "hours": f"{s['start']}-{s['end']}"} for s in c.db.list_schedules()],
        }

    def tool_take_photo(self, a, chat_id, owner, lang):
        c = self.ctx
        if c.watcher is None or c.bot is None:
            return {"ok": False, "error": "camera not available"}
        sent = c.bot.send_camera_photo(chat_id, lang)
        if sent is None:
            return {"ok": False, "error": "could not get a frame from the camera"}
        path, faces = sent
        out = {"ok": True, "photo_sent_to_owner": True, "faces_visible": faces or "nobody"}
        if a.get("describe"):
            out["description"] = ai.describe_image(path, lang) or "description not available"
        return out

    def tool_get_access_logs(self, a, chat_id, owner, lang):
        days = float(a.get("days") or 1)
        since = now() - timedelta(days=days)
        name = (a.get("name") or "").strip().lower()
        rows = [e for e in self.ctx.db.logs_since(since)
                if not name or (e.get("name") or "").lower() == name]
        compact = [{"time": parse_time(e["time"]).strftime("%a %d %b %H:%M"), "name": e.get("name"),
                    "result": e.get("result"), "method": e.get("method")} for e in rows[-60:]]
        return {"period_days": days, "count": len(rows), "entries": compact}

    def tool_request_unlock(self, a, chat_id, owner, lang):
        secs = int(max(1, min(float(a.get("seconds") or config.UNLOCK_SECONDS), config.MAX_UNLOCK_SECONDS)))
        if self.ctx.bot is None:
            return {"ok": False, "error": "no Telegram"}
        self.ctx.bot.send_message(chat_id, t("confirm_unlock", lang, secs=secs), buttons=[[
            (t("btn_confirm_unlock", lang), f"confirm:unlock:{secs}"),
            (t("btn_cancel", lang), "confirm:cancel")]])
        return {"ok": True, "confirmation_buttons_sent": True,
                "note": "the door opens only when the owner taps the button"}

    def tool_lock_door(self, a, chat_id, owner, lang):
        self.ctx.door.lock(method="telegram", who=owner)
        self.ctx.db.log_access("owner", "locked", "telegram", by=owner)
        return {"ok": True, "door": "locked"}

    def tool_add_guest(self, a, chat_id, owner, lang):
        name = (a.get("name") or "").strip()
        hours = max(0.25, min(float(a.get("hours") or 24), 24 * 30))
        if not name:
            return {"error": "name missing"}
        expires = self.ctx.db.add_guest(name, hours, added_by=owner)
        return {"ok": True, "name": name, "valid_until": expires.strftime("%a %d %b %H:%M"),
                "face_enrolled": self._enrolled(name)}

    def tool_remove_guest(self, a, chat_id, owner, lang):
        return {"ok": self.ctx.db.remove_guest((a.get("name") or "").strip())}

    def tool_set_schedule(self, a, chat_id, owner, lang):
        name = (a.get("name") or "").strip()
        days = parse_days(str(a.get("days") or ""))
        start, end = parse_time_of_day(str(a.get("start"))), parse_time_of_day(str(a.get("end")))
        self.ctx.db.set_schedule(name, days, start, end, added_by=owner)
        return {"ok": True, "name": name, "days": describe_days(days), "start": start, "end": end,
                "face_enrolled": self._enrolled(name)}

    def tool_remove_schedule(self, a, chat_id, owner, lang):
        return {"ok": self.ctx.db.remove_schedule((a.get("name") or "").strip())}

    def tool_enroll_person(self, a, chat_id, owner, lang):
        name = (a.get("name") or "").strip()
        if not name or self.ctx.watcher is None:
            return {"ok": False, "error": "camera not available" if name else "name missing"}
        self.ctx.watcher.request_enroll(name, owner, lang)
        return {"ok": True, "instructions": f"{name} must stand in front of the door camera within "
                f"{config.ENROLL_TIMEOUT_MINUTES:g} minutes; the owner gets a message when done"}

    def tool_answer_visitor(self, a, chat_id, owner, lang):
        if self.ctx.desk is None:
            return {"ok": False, "error": "no visitor system"}
        decision = "approved" if a.get("decision") == "approve" else "denied"
        status, _ = self.ctx.desk.decide(None, decision, owner)
        return {"ok": status == "ok", "status": {"ok": decision, "none": "nobody is waiting",
                                                 "already": "already answered"}[status]}

    def _enrolled(self, name: str) -> bool:
        w = self.ctx.watcher
        return bool(w) and name.lower() in (n.lower() for n in w.recognizer.store.names())
