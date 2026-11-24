"""AI assistant tools, the new bot flows (✅/❌, confirm-unlock, photos, voice replies,
/schedule) and the door panel's access rules — all with fakes, nothing goes online."""

import json
import time
from types import SimpleNamespace

import numpy as np
import pytest

import ai
import bot
import config
import tts
from agent import Agent, AgentContext
from commands import CommandHandler
from db import LocalDB
from recognizer import Face
from visitors import VisitorDesk

OWNER = 111


# --- fakes -----------------------------------------------------------------------------------------

class FakeTelegram:
    def __init__(self):
        self.calls = []

    def __call__(self, method, data, files, timeout):
        self.calls.append((method, data, files))
        return {"message_id": len(self.calls), "chat": {"id": OWNER}}

    def sent(self, method="sendMessage"):
        return [d for m, d, _ in self.calls if m == method]


def tool_call(name, args, i=0):
    return SimpleNamespace(id=f"call{i}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


class FakeLLM:
    """Replays scripted assistant turns: a list of tool-call lists, then a final text."""

    def __init__(self, turns):
        self.turns, self.seen = list(turns), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.seen.append(kw["messages"])
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        msg = (SimpleNamespace(content=turn, tool_calls=None) if isinstance(turn, str)
               else SimpleNamespace(content="", tool_calls=turn))
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class FakeWatcher:
    def __init__(self):
        self.camera_on = False
        self.recognizer = SimpleNamespace(store=SimpleNamespace(names=lambda: ["Abhinav"]))
        self.enrolls = []

    def request_photo(self, timeout=12):
        return np.zeros((48, 64, 3), np.uint8), [Face("Abhinav", 0.3, (5, 40, 40, 5), None)]

    def request_enroll(self, name, by, lang="en"):
        self.enrolls.append(name)
        return f"enrolling {name}"


@pytest.fixture
def world(hw, door, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path / "snaps")
    db = LocalDB(tmp_path / "db.json")
    api = FakeTelegram()
    handler = CommandHandler(door, hw, db)
    tg = bot.TelegramBot(handler, token="TEST", owners=[OWNER], api_call=api)
    desk = VisitorDesk(hw, door, db, notify=tg, timeout=2)
    handler.visitors, tg.desk, tg.watcher = desk, desk, FakeWatcher()
    agent = Agent(AgentContext(hw, door, db, watcher=tg.watcher, desk=desk, bot=tg))
    yield SimpleNamespace(db=db, api=api, tg=tg, desk=desk, door=door, agent=agent, handler=handler)
    desk.stop()
    tg.stop()
    time.sleep(0.05)
    db.close()


def use_llm(monkeypatch, turns):
    llm = FakeLLM(turns)
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr(config, "AI_AGENT_MODELS", ["openai/gpt-oss-20b"])
    monkeypatch.setattr(ai, "_get_client", lambda: llm)
    monkeypatch.setattr(ai, "_chosen", {"agent": "openai/gpt-oss-20b"})
    return llm


def wait_sent(api, n=1, method="sendMessage", timeout=3):
    end = time.monotonic() + timeout
    while len(api.sent(method)) < n and time.monotonic() < end:
        time.sleep(0.02)
    return api.sent(method)


def update(text=None, **extra):
    m = {"message_id": 5, "date": int(time.time()), "chat": {"id": OWNER, "type": "private"},
         "from": {"id": OWNER, "first_name": "Abhinav", "language_code": "en"}}
    if text is not None:
        m["text"] = text
    m.update(extra)
    return {"update_id": 1, "message": m}


def tap(data, message_id=77):
    return {"update_id": 2, "callback_query": {"id": "cb", "data": data,
            "from": {"id": OWNER, "first_name": "Abhinav"},
            "message": {"message_id": message_id, "chat": {"id": OWNER, "type": "private"}}}}


# --- the assistant ----------------------------------------------------------------------------------

def test_agent_takes_photo(world, monkeypatch):
    llm = use_llm(monkeypatch, [[tool_call("take_photo", {})], "Here's the door: Abhinav is there."])
    reply = world.agent.run("send me the current camera photo", OWNER, "Abhinav", "en")
    assert reply == "Here's the door: Abhinav is there."
    assert world.api.sent("sendPhoto")  # the photo really went out
    tool_msg = llm.seen[1][-1]
    assert tool_msg["role"] == "tool" and "Abhinav" in tool_msg["content"]


def test_agent_unlock_needs_a_tap(world, monkeypatch):
    use_llm(monkeypatch, [[tool_call("request_unlock", {"seconds": 5})], "Tap ✅ to open."])
    world.agent.run("open the door for the plumber", OWNER, "Abhinav", "en")
    msg = wait_sent(world.api)[0]
    assert "confirm:unlock:5" in msg["reply_markup"]
    assert world.door.is_locked  # nothing opens until the owner taps


def test_agent_counts_visits(world, monkeypatch):
    for _ in range(3):
        world.db.log_access("Ravi", "granted", "face")
    world.db.log_access("Mom", "granted", "face")
    world.db._writer.submit(lambda: None).result(2)
    llm = use_llm(monkeypatch, [[tool_call("get_access_logs", {"days": 7, "name": "ravi"})],
                                "Ravi came 3 times this week."])
    assert world.agent.run("how many times did Ravi come this week?", OWNER, "Abhinav", "en") == \
        "Ravi came 3 times this week."
    assert json.loads(llm.seen[1][-1]["content"])["count"] == 3


def test_agent_sets_schedule_and_answers_visitor(world, monkeypatch, tmp_path):
    a = world.desk.handle_visitor(tmp_path / "x.jpg")
    use_llm(monkeypatch, [[tool_call("set_schedule", {"name": "Lakshmi", "days": "mon-sat",
                                                      "start": "8:00", "end": "10:00"}, 0),
                           tool_call("answer_visitor", {"decision": "deny"}, 1)], "Done."])
    assert world.agent.run("maid Lakshmi Mon-Sat 8-10, and don't let the visitor in",
                           OWNER, "Abhinav", "en") == "Done."
    assert world.db.get_schedule("lakshmi")["start"] == "08:00"
    assert a.decision == "denied"


def test_agent_failure_is_friendly(world, monkeypatch):
    use_llm(monkeypatch, [RuntimeError("rate limited")])
    assert "AI assistant" in world.agent.run("anything", OWNER, "Abhinav", "en")


# --- bot flows -------------------------------------------------------------------------------------

def test_visitor_buttons(world, tmp_path):
    a = world.desk.handle_visitor(tmp_path / "x.jpg")
    world.tg.handle_update(tap(f"approve:{a.id}"))
    assert a.decision == "approved" and a.decided_by == "Abhinav"
    toast = next(d for m, d, _ in world.api.calls if m == "answerCallbackQuery" and d.get("text"))
    assert "Letting them in" in toast["text"]
    end = time.monotonic() + 3
    while world.door.is_locked and time.monotonic() < end:
        time.sleep(0.02)
    assert not world.door.is_locked


def test_yes_text_answers_visitor(world, tmp_path):
    a = world.desk.handle_visitor(tmp_path / "x.jpg")
    world.tg.handle_update(update("yes"))
    assert a.decision == "approved"


def test_confirm_unlock_and_cancel(world):
    world.tg.handle_update(tap("confirm:cancel"))
    assert "stays locked" in wait_sent(world.api)[0]["text"]
    world.tg.handle_update(tap("confirm:unlock:5"))
    assert not world.door.is_locked
    assert any(m == "editMessageReplyMarkup" for m, _, _ in world.api.calls)  # buttons removed


def test_photo_command(world):
    world.tg.handle_update(update("/photo"))
    photo = wait_sent(world.api, method="sendPhoto")[0]
    assert "Abhinav" in photo["caption"]


def test_unknown_goes_to_assistant_but_negated_does_not(world, monkeypatch):
    calls = []
    world.tg.agent = SimpleNamespace(enabled=lambda: True,
                                     run=lambda text, chat, owner, lang: calls.append(text) or "agent reply")
    world.tg.handle_update(update("tell me something clever"))
    assert calls == ["tell me something clever"]
    world.tg.handle_update(update("don't open the door"))
    assert calls == ["tell me something clever"]  # negated unlock never reaches the AI
    assert world.door.is_locked


def test_voice_note_gets_voice_reply(world, monkeypatch):
    monkeypatch.setattr(config, "VOICE_REPLIES", True)
    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "transcribe_bytes", lambda audio, ct: ("lock the door", "en"))
    monkeypatch.setattr(ai, "parse_intent", lambda text, language_hint=None: {
        "intent": "lock", "args": {}, "language": "en", "source": "fake"})
    monkeypatch.setattr(world.tg, "download_file", lambda fid: b"ogg")
    spoken = []
    monkeypatch.setattr(tts, "synthesize", lambda text, lang: spoken.append((text, lang)) or
                        (b"OggS", "reply.ogg", "audio/ogg"))
    world.tg.handle_update(update(voice={"file_id": "v1", "mime_type": "audio/ogg"}))
    voice = wait_sent(world.api, method="sendVoice")
    assert voice and spoken and "Heard" not in spoken[0][0]  # speaks the answer, not the transcript


def test_schedule_slash_command(world):
    world.tg.handle_update(update("/schedule Lakshmi mon-sat 8am-10am"))
    assert "Lakshmi" in wait_sent(world.api)[0]["text"]
    assert world.db.get_schedule("Lakshmi")["end"] == "10:00"


# --- voice text cleaning --------------------------------------------------------------------------

def test_clean_for_speech():
    assert tts.clean_for_speech("🔓 *Unlocked* for 10 s.\n• Mon–Sat") == "Unlocked for 10 s. Mon to Sat"


def test_tls_verification_is_forced():
    import requests

    assert getattr(requests.Session.send, "_facekey_verified", False)


# --- panel ------------------------------------------------------------------------------------------

def test_panel_local_and_key(world, monkeypatch):
    ctx = {"hw": world.handler.hw, "door": world.door, "db": world.db, "desk": world.desk}
    monkeypatch.setattr(config, "PANEL_KEY", "s3cret")
    c = bot.create_app(None, ctx).test_client()
    assert c.get("/panel").status_code == 200                     # localhost: fine
    state = c.get("/api/state").get_json()
    assert state["locked"] and state["simulated"] is False
    remote = {"REMOTE_ADDR": "192.168.1.50"}
    assert c.get("/api/state", environ_base=remote).status_code == 404
    assert c.get("/panel?key=wrong", environ_base=remote).status_code == 404
    assert c.get("/panel?key=s3cret", environ_base=remote).status_code == 200
    assert c.get("/api/state", environ_base=remote).status_code == 200  # cookie remembered
