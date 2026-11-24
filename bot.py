"""
Telegram bot for FaceKey.

FaceKey *polls* Telegram (long-polling getUpdates), so it needs no public URL,
no ngrok and no open router ports: it works the same on the Mac and on the Pi
behind home Wi-Fi.

Incoming
    text           -> AI / keyword intent -> door + database -> reply (same language)
    voice notes    -> Whisper (Groq/OpenAI) -> same as text; reply shows what was heard
    /commands      -> /status /unlock /lock /logs /today /guests /addguest /removeguest /enroll /help
    button taps    -> inline buttons (🔓 Unlock / 🔒 Lock; ✅/❌ visitor approval in Phase 5)
Outgoing
    send_message / send_photo / notify_owners: background threads, never block the camera.

Security: only numeric Telegram user IDs in OWNER_TELEGRAM_IDS are obeyed;
everyone else is ignored. Messages sent while FaceKey was offline are not executed.

Also here: a tiny localhost-only Flask server (/health, /debug/sim for the
mock-mode simulator).
"""

from __future__ import annotations

import html
import json
import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import requests
from flask import Flask, Response, abort, request
from werkzeug.serving import make_server

import ai
import config
from commands import CommandHandler
from messages import t

log = logging.getLogger("bot")

API = "https://api.telegram.org"
LANGS = ("en", "kn", "hi")
MAX_FILE_BYTES = 20 * 1024 * 1024  # Telegram bots can download files up to 20 MB

# /command -> intent
SLASH = {"start": "help", "help": "help", "status": "status", "unlock": "unlock", "open": "unlock",
         "lock": "lock", "logs": "logs", "today": "today", "guests": "list_guests",
         "photo": "photo", "schedules": "schedule_list", "yes": "approve", "no": "deny"}
# /command <args> -> text for the keyword parser, which extracts the args
SLASH_WITH_ARGS = {"addguest": "add guest", "removeguest": "remove guest", "enroll": "enroll"}
BOT_COMMANDS = [
    ("status", "Is the door locked?"), ("photo", "Photo from the door camera"),
    ("unlock", "Unlock for 10 s"), ("lock", "Lock now"),
    ("logs", "Last 5 events"), ("today", "Who came today"), ("guests", "Active guests"),
    ("addguest", "addguest <name> <hours>"), ("removeguest", "removeguest <name>"),
    ("schedule", "schedule <name> mon-sat 08:00-10:00"), ("schedules", "Recurring access"),
    ("unschedule", "unschedule <name>"),
    ("enroll", "enroll <name> — add a new face"), ("help", "What I can do"),
]
BUTTON_INTENTS = {"unlock", "lock", "status", "logs"}  # allowed in "do:<intent>" buttons


def parse_schedule_args(rest: str) -> dict:
    """"Lakshmi mon-sat 08:00-10:00" -> {name, days, start, end}; {} if it doesn't parse."""
    from db import parse_days, parse_time_of_day

    parts = rest.split()
    if len(parts) < 3:
        return {}
    try:
        start, end = (parse_time_of_day(x) for x in parts[-1].split("-", 1))
        days = parse_days(parts[-2])
    except (ValueError, IndexError):
        return {}
    return {"name": " ".join(parts[:-2]), "days": days, "start": start, "end": end}


class TelegramError(RuntimeError):
    def __init__(self, description: str, code: int | None = None):
        super().__init__(description)
        self.code = code


def to_html(text: str) -> str:
    """Our texts use *bold* (WhatsApp style). Telegram HTML: escape first, then <b>."""
    return re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", html.escape(text, quote=False))


def keyboard(rows: list[list[tuple[str, str]]]) -> dict:
    return {"inline_keyboard": [[{"text": label, "callback_data": data} for label, data in row]
                                for row in rows]}


class TelegramBot:
    """
    `api_call(method, data, files, timeout) -> result` can be swapped for a fake in tests.
    `callbacks[prefix] = fn(arg, user_id, chat_id, lang, message) -> reply|None` lets
    other modules own buttons (Phase 5 uses "approve:<id>" / "deny:<id>").
    """

    def __init__(self, handler: CommandHandler, token: str | None = None,
                 owners: list[int] | None = None, api_call: Callable | None = None):
        self.handler = handler
        self.token = config.TELEGRAM_BOT_TOKEN if token is None else token
        self.owners = set(config.OWNER_TELEGRAM_IDS if owners is None else owners)
        self._api_call = api_call or self._http_api
        self.session = requests.Session()
        self.out = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tg-send")
        self.workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tg-cmd")
        self.callbacks: dict[str, Callable] = {}
        self.desk = None      # visitors.VisitorDesk: ✅/❌ for visitors (set by main.py)
        self.watcher = None   # watcher.FaceWatcher: photos on request (set by main.py)
        self.agent = None     # agent.Agent: free-form requests (set by main.py)
        self.username: str | None = None
        self._stop = threading.Event()
        self._offset = 0
        self._lang: dict[int, str] = {}  # chat_id -> language the owner last used

    # --- Telegram HTTP API ------------------------------------------------------------

    def _redact(self, s: str) -> str:
        return s.replace(self.token, "<token>") if self.token else s

    def _http_api(self, method: str, data: dict, files: dict | None, timeout: float):
        try:
            r = self.session.post(f"{API}/bot{self.token}/{method}", data=data, files=files,
                                  timeout=timeout)
        except requests.RequestException as e:
            raise TelegramError(self._redact(str(e))) from None
        try:
            body = r.json()
        except ValueError:
            raise TelegramError(f"HTTP {r.status_code}", r.status_code) from None
        if not body.get("ok"):
            raise TelegramError(body.get("description", "unknown error"),
                                body.get("error_code", r.status_code))
        return body.get("result")

    def api(self, method: str, _files: dict | None = None, _timeout: float = 15, **params):
        data = {k: json.dumps(v) if isinstance(v, (dict, list)) else v
                for k, v in params.items() if v is not None}
        return self._api_call(method, data, _files, _timeout)

    def api_quiet(self, method: str, **params) -> None:
        try:
            self.api(method, **params)
        except TelegramError as e:
            log.debug("%s failed: %s", method, e)

    def download_file(self, file_id: str) -> bytes:
        info = self.api("getFile", file_id=file_id)
        if (info.get("file_size") or 0) > MAX_FILE_BYTES:
            raise ValueError("file too large for a bot to download (20 MB max)")
        try:
            r = self.session.get(f"{API}/file/bot{self.token}/{info['file_path']}", timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            raise TelegramError(self._redact(str(e))) from None
        return r.content

    # --- lifecycle ------------------------------------------------------------------------

    def start(self) -> bool:
        if not self.token:
            log.warning("TELEGRAM_BOT_TOKEN not set: bot is off (door + simulator still work)")
            return False
        try:
            me = self.api("getMe")
        except TelegramError as e:
            log.error("Telegram: %s — check TELEGRAM_BOT_TOKEN and the internet connection", e)
            return False
        self.username = me.get("username")
        self.api_quiet("deleteWebhook")  # polling only works with no webhook set
        self.api_quiet("setMyCommands",
                       commands=[{"command": c, "description": d} for c, d in BOT_COMMANDS])
        if self.owners:
            log.info("Telegram bot @%s online, owners %s", self.username, sorted(self.owners))
        else:
            log.warning("Telegram bot @%s online in SETUP MODE: message it from your phone "
                        "and it will reply with your Telegram ID", self.username)
        threading.Thread(target=self._poll_loop, name="tg-poll", daemon=True).start()
        return True

    def stop(self) -> None:
        self._stop.set()
        self.workers.shutdown(wait=False, cancel_futures=True)
        self.out.shutdown(wait=False)

    def _poll_loop(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                updates = self.api("getUpdates", offset=self._offset or None, timeout=25,
                                   allowed_updates=["message", "callback_query"], _timeout=35)
                backoff = 1.0
            except TelegramError as e:
                if self._stop.is_set():
                    break
                if e.code == 409:
                    log.error("Telegram: another program is using this bot token (FaceKey "
                              "running on the Pi AND the Mac?). Retrying in 10 s")
                    wait = 10.0
                elif e.code == 401:
                    log.error("Telegram: token rejected (401) — fix TELEGRAM_BOT_TOKEN")
                    wait = 60.0
                else:
                    log.warning("Telegram unreachable (%s) — retrying in %gs", e, backoff)
                    wait, backoff = backoff, min(backoff * 2, 30)
                self._stop.wait(wait)
                continue
            for upd in updates or []:
                self._offset = upd["update_id"] + 1
                try:
                    self.workers.submit(self._safe_handle, upd)
                except RuntimeError:  # shutting down
                    return

    # --- incoming -----------------------------------------------------------------------------

    def _safe_handle(self, upd: dict) -> None:
        try:
            self.handle_update(upd)
        except Exception:
            log.exception("failed to handle Telegram update %s", upd.get("update_id"))

    def _lang_for(self, chat_id: int, user: dict) -> str:
        code = (user.get("language_code") or "")[:2]
        return self._lang.get(chat_id) or (code if code in LANGS else "en")

    def _authorised(self, uid: int, chat_id: int, name: str) -> bool:
        if uid in self.owners:
            return True
        if not self.owners:  # setup mode: tell people their own ID, obey nobody
            log.warning("SETUP: %s has Telegram ID %s -> put OWNER_TELEGRAM_IDS=%s in .env and "
                        "restart FaceKey", name, uid, uid)
            self.send_message(chat_id, t("setup_id", "en", id=uid))
        else:
            log.warning("ignored message from non-owner %s (Telegram ID %s)", name, uid)
        return False

    def handle_update(self, upd: dict) -> None:
        if "callback_query" in upd:
            self._handle_button(upd["callback_query"])
            return
        msg = upd.get("message")
        if not msg or msg.get("chat", {}).get("type") != "private":
            return  # only 1-to-1 chats with the bot
        user, chat_id = msg.get("from", {}), msg["chat"]["id"]
        uid, name = user.get("id"), user.get("first_name") or "owner"
        if not self._authorised(uid, chat_id, name):
            return
        lang = self._lang_for(chat_id, user)

        age = time.time() - msg.get("date", time.time())
        if age > config.STALE_MESSAGE_SECONDS:
            log.warning("not executing %.0fs-old message from %s (sent while FaceKey was offline)",
                        age, name)
            self.send_message(chat_id, t("stale", lang))
            return

        text = (msg.get("text") or msg.get("caption") or "").strip()
        voice = msg.get("voice") or msg.get("audio")
        heard = voice_lang = None
        if voice:
            if not ai.enabled():
                self.send_message(chat_id, t("voice_needs_ai", lang))
                return
            self.api_quiet("sendChatAction", chat_id=chat_id, action="typing")
            try:
                audio = self.download_file(voice["file_id"])
                heard, voice_lang = ai.transcribe_bytes(audio, voice.get("mime_type") or "audio/ogg")
            except Exception as e:  # noqa: BLE001
                log.error("voice note failed: %s", self._redact(ai._explain(e)))
                heard = ""
            if not heard:
                self.send_message(chat_id, t("voice_failed", voice_lang or lang))
                return
            text = heard
        if not text:  # sticker, photo without caption, ...
            self.send_message(chat_id, t("help", lang))
            return

        if not text.startswith("/") and ai.enabled() and not voice:
            self.api_quiet("sendChatAction", chat_id=chat_id, action="typing")
        parsed = self._parse(text, voice_lang, lang)
        lang = parsed["language"]
        self._lang[chat_id] = lang
        intent = parsed["intent"]
        log.info('%s: "%s" -> %s %s [%s via %s]', name, text[:80], intent,
                 parsed["args"] or "", lang, parsed["source"])

        if intent == "photo":
            reply = self._photo_reply(chat_id, lang)
        elif intent == "assistant" or (intent == "unknown" and not parsed["args"].get("blocked")
                                       and self.agent is not None and self.agent.enabled()):
            reply = self.agent.run(text, chat_id, name, lang) if self.agent else t("unknown", lang)
        else:
            reply = self.handler.handle(intent, parsed["args"], name, lang)

        spoken = reply
        if heard:  # show what Whisper heard so the owner can spot mistakes
            reply = t("heard", lang, text=heard[:200]) + "\n" + reply
        if reply:
            self.send_message(chat_id, reply, buttons=self._buttons_for(intent, lang))
        if voice and spoken and config.VOICE_REPLIES:
            self.send_voice_reply(chat_id, spoken, lang)

    def _photo_reply(self, chat_id: int, lang: str) -> str:
        """Send a fresh door photo; the text reply is empty unless something failed."""
        self.api_quiet("sendChatAction", chat_id=chat_id, action="upload_photo")
        return "" if self.send_camera_photo(chat_id, lang) else t("photo_failed", lang)

    def send_camera_photo(self, chat_id: int, lang: str):
        """Wake the camera, take a picture (faces boxed and named), send it.
        -> (path, [names]) or None. Blocks the calling worker thread a few seconds."""
        if self.watcher is None:
            return None
        got = self.watcher.request_photo()
        if got is None:
            return None
        from camera import save_snapshot

        img, faces = got
        path = save_snapshot(img, "photo")
        names = [f.name or "unknown" for f in faces]
        who = t("photo_faces", lang, names=", ".join(names)) if names else t("photo_faces_none", lang)
        self.send_photo(chat_id, t("photo_caption", lang, time=time.strftime("%H:%M"), faces=who),
                        path).result(timeout=30)
        return path, names

    def _parse(self, text: str, voice_lang: str | None, lang: str) -> dict:
        if text.startswith("/"):
            cmd, _, rest = text[1:].partition(" ")
            cmd = cmd.split("@")[0].lower()  # "/status@FaceKeyBot" -> "status"
            if cmd in SLASH_WITH_ARGS:
                parsed = ai.fallback_parse(f"{SLASH_WITH_ARGS[cmd]} {rest}".strip())
            elif cmd == "schedule":
                parsed = {"intent": "schedule_set", "args": parse_schedule_args(rest)}
            elif cmd == "unschedule":
                parsed = {"intent": "schedule_remove", "args": {"name": rest.strip()}}
            else:
                parsed = {"intent": SLASH.get(cmd, "unknown"), "args": {}}
            return {**parsed, "language": lang, "source": "command"}
        return ai.parse_intent(text, language_hint=voice_lang)

    def _buttons_for(self, intent: str, lang: str) -> list | None:
        unlock = (t("btn_unlock", lang), "do:unlock")
        lock = (t("btn_lock", lang), "do:lock")
        if intent == "status":
            return [[unlock, lock]]
        if intent == "unlock":
            return [[lock]]
        return None

    def _handle_button(self, cq: dict) -> None:
        user = cq.get("from", {})
        uid, name = user.get("id"), user.get("first_name") or "owner"
        msg = cq.get("message") or {}
        chat_id = msg.get("chat", {}).get("id", uid)
        if uid not in self.owners:
            self.api_quiet("answerCallbackQuery", callback_query_id=cq.get("id"))
            log.warning("ignored button tap from non-owner %s (Telegram ID %s)", name, uid)
            return
        lang = self._lang_for(chat_id, user)
        data = cq.get("data") or ""
        prefix, _, arg = data.partition(":")
        log.info("%s tapped [%s]", name, data)
        toast, reply, intent = None, None, None
        if prefix in ("approve", "deny") and self.desk is not None:
            decision = "approved" if prefix == "approve" else "denied"
            status, a = self.desk.decide(arg, decision, name)
            toast = (t("decision_ack_" + prefix, lang) if status == "ok" else
                     t("visitor_already", lang, decision=a.decision if a else "?") if status == "already"
                     else t("no_pending", lang))
        elif prefix == "confirm":
            self.clear_buttons(chat_id, msg.get("message_id"))
            if arg.startswith("unlock"):
                secs = float(arg.split(":", 1)[1]) if ":" in arg else None
                secs = self.handler.door.unlock(secs, method="telegram", who=name)
                self.handler.db.log_access("owner", "unlocked", "telegram", by=name, via="assistant")
                reply, intent = t("unlocked", lang, secs=round(secs)), "unlock"
            else:
                reply = t("unlock_cancelled", lang)
        elif prefix in self.callbacks:
            reply = self.callbacks[prefix](arg, uid, chat_id, lang, msg)
        elif prefix == "do" and arg in BUTTON_INTENTS:
            reply, intent = self.handler.handle(arg, {}, name, lang), arg
        self.api_quiet("answerCallbackQuery", callback_query_id=cq.get("id"), text=toast)
        if reply:
            self.send_message(chat_id, reply, buttons=self._buttons_for(intent, lang) if intent else None)

    # --- outgoing -----------------------------------------------------------------------------

    def _submit(self, fn, *args) -> Future:
        try:
            return self.out.submit(fn, *args)
        except RuntimeError:  # bot already stopped (FaceKey shutting down)
            log.debug("Telegram stopped — message dropped")
            done: Future = Future()
            done.set_result(None)
            return done

    def send_message(self, chat_id: int, text: str, buttons: list | None = None) -> Future:
        return self._submit(self._send, "sendMessage", chat_id, text, buttons, None)

    def send_photo(self, chat_id: int, caption: str, path: str | Path,
                   buttons: list | None = None) -> Future:
        return self._submit(self._send, "sendPhoto", chat_id, caption, buttons, Path(path))

    def notify_owners(self, text: str, image_path: str | Path | None = None,
                      buttons: list | None = None) -> list[Future]:
        if not self.owners:
            log.warning("no OWNER_TELEGRAM_IDS set — nobody to notify: %s", text.splitlines()[0])
        return [self.send_photo(o, text, image_path, buttons) if image_path
                else self.send_message(o, text, buttons) for o in self.owners]

    def notify_owners_each(self, render: Callable[[str], str | None],
                           image_path: str | Path | None = None,
                           buttons_fn: Callable[[str], list] | None = None) -> list[Future]:
        """Send each owner render(their_language); skip owners where it returns None."""
        out = []
        for o in self.owners:
            lang = self._lang.get(o, "en")
            text = render(lang)
            if text is None:
                continue
            buttons = buttons_fn(lang) if buttons_fn else None
            out.append(self.send_photo(o, text, image_path, buttons) if image_path
                       else self.send_message(o, text, buttons))
        if not self.owners:
            log.warning("no OWNER_TELEGRAM_IDS set — nobody to notify")
        return out

    def notify_owners_t(self, key: str, image_path: str | Path | None = None,
                        buttons: list | None = None, buttons_fn: Callable[[str], list] | None = None,
                        **kw) -> list[Future]:
        """Each owner gets message `key` in the language they last used."""
        return self.notify_owners_each(lambda lang: t(key, lang, **kw), image_path,
                                       buttons_fn or ((lambda _lang: buttons) if buttons else None))

    def send_voice_reply(self, chat_id: int, text: str, lang: str) -> Future:
        """Speak `text` (gTTS) and send it as a voice note, in the background."""
        def work():
            import tts

            audio = tts.synthesize(text, lang)
            if audio is None or not self.token:
                return None
            data, filename, mime = audio
            try:
                return self.api("sendVoice", chat_id=chat_id,
                                _files={"voice": (filename, data, mime)}, _timeout=40)
            except TelegramError as e:
                log.error("voice reply failed: %s", e)
                return None
        return self._submit(work)

    def clear_buttons(self, chat_id, message_id) -> None:
        if chat_id is None or message_id is None or not self.token:
            return
        self.api_quiet("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id,
                       reply_markup={"inline_keyboard": []})

    def _send(self, method: str, chat_id: int, text: str, buttons: list | None,
              photo: Path | None):
        if not self.token:
            log.info("[telegram off] -> %s: %s", chat_id, text.replace("\n", " | "))
            return None
        limit = 1000 if photo else 4000  # Telegram: 1024 caption / 4096 message
        params = {"chat_id": chat_id, "parse_mode": "HTML",
                  ("caption" if photo else "text"): to_html(text[:limit])}
        if buttons:
            params["reply_markup"] = keyboard(buttons)
        try:
            if photo:
                with open(photo, "rb") as f:
                    return self.api(method, _files={"photo": (photo.name, f, "image/jpeg")},
                                    _timeout=30, **params)
            return self.api(method, **params)
        except (TelegramError, OSError) as e:
            hint = (" — the owner must open the bot and press Start first (or unblock it)"
                    if getattr(e, "code", None) in (400, 403) and "chat" in str(e).lower() else "")
            log.error("Telegram %s to %s failed: %s%s", method, chat_id, e, hint)
            return None


# --- local debug server ---------------------------------------------------------------------------

def _is_local_request() -> bool:
    return request.remote_addr in ("127.0.0.1", "::1") and "X-Forwarded-For" not in request.headers


def create_app(sim=None, panel_ctx: dict | None = None) -> Flask:
    """panel_ctx = {hw, door, db, watcher, desk} enables the door panel at /panel."""
    app = Flask("facekey")

    @app.get("/health")
    def health():
        return "ok"

    ctx = dict(panel_ctx or {})
    if not ctx and sim is not None and getattr(sim, "hw", None) is not None:
        ctx = {"hw": sim.hw, "door": sim.door, "db": getattr(sim, "db", None),
               "watcher": getattr(sim, "watcher", None)}
    if ctx.get("hw") is not None and ctx.get("door") is not None:
        import panel

        if config.FLASK_HOST not in ("127.0.0.1", "localhost", "::1") and not config.PANEL_KEY:
            log.warning("panel not served: FLASK_HOST=%s needs a PANEL_KEY in .env", config.FLASK_HOST)
        else:
            panel.register(app, ctx["hw"], ctx["door"], ctx.get("db"), ctx.get("watcher"),
                           sim=sim, desk=ctx.get("desk"))

    if sim is not None:
        @app.route("/debug/sim", methods=["GET", "POST"])
        def debug_sim():
            if not _is_local_request():
                abort(404)
            return Response(sim.handle(request.values.get("cmd", "s")) + "\n", mimetype="text/plain")

    return app


class BotServer:
    """Flask on a background thread with a clean shutdown()."""

    def __init__(self, app: Flask):
        logging.getLogger("werkzeug").setLevel(logging.WARNING)
        self.server = make_server(config.FLASK_HOST, config.FLASK_PORT, app, threaded=True)
        self.thread = threading.Thread(target=self.server.serve_forever, name="flask", daemon=True)

    def start(self) -> None:
        self.thread.start()
        log.info("Debug server on http://%s:%d (try /debug/sim?cmd=s)", config.FLASK_HOST,
                 config.FLASK_PORT)

    def stop(self) -> None:
        self.server.shutdown()
