"""Telegram bot against a fake Telegram API: owners only, /commands, voice notes,
buttons, stale messages, photos. Plus the localhost debug server."""

import json
import os
import time

import pytest

import ai
import bot
import camera
import config
from commands import CommandHandler
from db import LocalDB

OWNER = 111
STRANGER = 999


class FakeTelegram:
    def __init__(self):
        self.calls = []

    def __call__(self, method, data, files, timeout):
        self.calls.append((method, data, files))
        if method == "getFile":
            return {"file_path": "voice/1.oga", "file_size": 1000}
        if method == "getMe":
            return {"username": "FaceKeyTestBot"}
        return {"message_id": 1}

    def sent(self, method="sendMessage"):
        return [d for m, d, _ in self.calls if m == method]


def make_bot(hw, door, tmp_path, owners=(OWNER,)):
    db = LocalDB(path=tmp_path / "db.json")
    api = FakeTelegram()
    b = bot.TelegramBot(CommandHandler(door, hw, db), token="TEST", owners=list(owners), api_call=api)
    return b, api, db


@pytest.fixture
def tg(hw, door, tmp_path):
    b, api, db = make_bot(hw, door, tmp_path)
    yield b, api, door
    b.stop()
    db.close()


def update(text=None, uid=OWNER, age=0, chat_type="private", **extra):
    m = {"message_id": 5, "date": int(time.time() - age),
         "chat": {"id": uid, "type": chat_type},
         "from": {"id": uid, "first_name": "Abhinav", "language_code": "en"}}
    if text is not None:
        m["text"] = text
    m.update(extra)
    return {"update_id": 1, "message": m}


def tap(data, uid=OWNER):
    return {"update_id": 2, "callback_query": {
        "id": "cb1", "data": data, "from": {"id": uid, "first_name": "Abhinav"},
        "message": {"chat": {"id": uid, "type": "private"}}}}


def wait_sent(api, n=1, method="sendMessage"):
    end = time.monotonic() + 3
    while len(api.sent(method)) < n and time.monotonic() < end:
        time.sleep(0.02)
    return api.sent(method)


def test_owner_text_unlocks_with_lock_button(tg):
    b, api, door = tg
    b.handle_update(update("unlock"))
    reply = wait_sent(api)[0]
    assert not door.is_locked
    assert "Unlocked" in reply["text"] and reply["parse_mode"] == "HTML"
    assert "do:lock" in reply["reply_markup"]


def test_slash_commands(tg):
    b, api, door = tg
    b.handle_update(update("/status@FaceKeyTestBot"))
    status = wait_sent(api)[0]
    assert "<b>LOCKED</b>" in status["text"]
    buttons = json.loads(status["reply_markup"])["inline_keyboard"][0]
    assert [x["callback_data"] for x in buttons] == ["do:unlock", "do:lock"]
    b.handle_update(update("/addguest Ravi 5"))
    assert "Ravi" in wait_sent(api, 2)[1]["text"]
    b.handle_update(update("/nonsense"))
    assert "help" in wait_sent(api, 3)[2]["text"]


def test_stranger_ignored(tg):
    b, api, door = tg
    b.handle_update(update("unlock", uid=STRANGER))
    time.sleep(0.2)
    assert api.sent() == [] and door.is_locked


def test_setup_mode_tells_id_but_obeys_nobody(hw, door, tmp_path):
    b, api, db = make_bot(hw, door, tmp_path, owners=())
    b.handle_update(update("unlock", uid=4242))
    reply = wait_sent(api)[0]["text"]
    assert "4242" in reply and "OWNER_TELEGRAM_IDS" in reply
    assert door.is_locked
    b.stop()
    db.close()


def test_stale_message_not_executed(tg):
    b, api, door = tg
    b.handle_update(update("unlock", age=config.STALE_MESSAGE_SECONDS + 60))
    assert "offline" in wait_sent(api)[0]["text"]
    assert door.is_locked


def test_group_chats_ignored(tg):
    b, api, door = tg
    b.handle_update(update("unlock", chat_type="group"))
    time.sleep(0.2)
    assert api.sent() == [] and door.is_locked


def test_button_tap_unlocks(tg):
    b, api, door = tg
    b.handle_update(tap("do:unlock"))
    assert "Unlocked" in wait_sent(api)[0]["text"]
    assert not door.is_locked
    assert api.sent("answerCallbackQuery")


def test_button_tap_from_stranger_ignored(tg):
    b, api, door = tg
    b.handle_update(tap("do:unlock", uid=STRANGER))
    time.sleep(0.2)
    assert api.sent() == [] and door.is_locked


def test_custom_button_handler(tg):
    b, api, _ = tg
    b.callbacks["approve"] = lambda arg, uid, chat, lang, msg: f"approved {arg}"
    b.handle_update(tap("approve:42"))
    assert wait_sent(api)[0]["text"] == "approved 42"


def test_voice_note_kannada(tg, monkeypatch):
    b, api, door = tg
    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "transcribe_bytes", lambda audio, ct: ("ಬಾಗಿಲು ತೆರೆ", "kn"))
    monkeypatch.setattr(b, "download_file", lambda file_id: b"oggdata")
    monkeypatch.setattr(ai, "parse_intent", lambda text, language_hint=None: {
        "intent": "unlock", "args": {}, "language": "kn", "source": "fake"})
    b.handle_update(update(voice={"file_id": "abc", "mime_type": "audio/ogg", "duration": 2}))
    reply = wait_sent(api)[0]["text"]
    assert reply.startswith("🎤 ಕೇಳಿದ್ದು: “ಬಾಗಿಲು ತೆರೆ”")
    assert "ತೆರೆದಿದೆ" in reply
    assert not door.is_locked


def test_voice_note_without_ai(tg):
    b, api, door = tg
    b.handle_update(update(voice={"file_id": "abc"}))
    assert "GROQ_API_KEY" in wait_sent(api)[0]["text"]
    assert door.is_locked


def test_voice_note_transcription_failure(tg, monkeypatch):
    b, api, door = tg
    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(b, "download_file", lambda file_id: (_ for _ in ()).throw(RuntimeError("x")))
    b.handle_update(update(voice={"file_id": "abc"}))
    assert "voice note" in wait_sent(api)[0]["text"]
    assert door.is_locked


def test_send_photo_with_buttons(tg, tmp_path):
    b, api, _ = tg
    img = tmp_path / "v.jpg"
    img.write_bytes(b"\xff\xd8jpeg")
    b.send_photo(OWNER, "Visitor *now* <b>", img, buttons=[[("✅ Let in", "approve:1")]]).result(3)
    method, data, files = api.calls[-1]
    assert method == "sendPhoto" and "photo" in files
    assert data["caption"] == "Visitor <b>now</b> &lt;b&gt;"
    assert "approve:1" in data["reply_markup"]


def test_notify_owners(tg):
    b, api, _ = tg
    for f in b.notify_owners("🚨 alarm"):
        f.result(3)
    assert api.sent()[0]["chat_id"] == OWNER


def test_to_html():
    assert bot.to_html("*Guest* <name> & co") == "<b>Guest</b> &lt;name&gt; &amp; co"


def test_debug_sim_local_only():
    sim = type("Sim", (), {"handle": lambda self, cmd: f"sim:{cmd}"})()
    c = bot.create_app(sim).test_client()
    assert c.get("/health").data == b"ok"
    assert c.get("/debug/sim?cmd=s").data == b"sim:s\n"
    assert c.get("/debug/sim?cmd=u", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404


def test_cleanup_old_snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SNAPSHOT_DIR", tmp_path)
    old, new = tmp_path / "old.jpg", tmp_path / "new.jpg"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    os.utime(old, (time.time() - 25 * 3600,) * 2)
    assert camera.cleanup_snapshots(24) == 1
    assert not old.exists() and new.exists()
