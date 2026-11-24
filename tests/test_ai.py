"""AI layer with a fake OpenAI/Groq client: parsing, fallback, safety, voice retries."""

import json
from types import SimpleNamespace

import pytest

import ai
import config


class FakeChat:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        content = r if isinstance(r, str) else json.dumps(r)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeSTT:
    """replies: {forced_language_or_None: (text, detected, avg_logprob)}"""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def create(self, **kw):
        lang = kw.get("language")
        self.calls.append(lang)
        text, detected, lp = self.replies[lang]
        return SimpleNamespace(text=text, language=detected, segments=[{"avg_logprob": lp}])


@pytest.fixture
def fake_ai(monkeypatch):
    def install(chat=(), stt=None):
        client = SimpleNamespace(chat=SimpleNamespace(completions=FakeChat(chat)),
                                 audio=SimpleNamespace(transcriptions=FakeSTT(stt or {})))
        monkeypatch.setattr(config, "AI_ENABLED", True)
        monkeypatch.setattr(config, "AI_PROVIDER", "groq")
        monkeypatch.setattr(ai, "_get_client", lambda: client)
        monkeypatch.setattr(ai, "_chosen", {"chat": "openai/gpt-oss-20b", "stt": "whisper-large-v3"})
        return client
    return install


def test_ai_result_used(fake_ai):
    c = fake_ai(chat=[{"intent": "add_guest", "args": {"name": "Ravi", "hours": "3"}, "language": "kn"}])
    r = ai.parse_intent("ರವಿಗೆ 3 ಗಂಟೆ ಅತಿಥಿ ಪ್ರವೇಶ ಕೊಡು")
    assert r == {"intent": "add_guest", "args": {"name": "Ravi", "hours": 3.0}, "language": "kn",
                 "source": "groq:openai/gpt-oss-20b"}
    call = c.chat.completions.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    assert call["reasoning_effort"] == "low"


@pytest.mark.parametrize("bad", [
    "not json at all",
    {"intent": "launch_missiles", "args": {}},
    ["a", "list"],
    RuntimeError("network down"),
])
def test_bad_ai_falls_back_to_keywords(fake_ai, bad):
    fake_ai(chat=[bad])
    r = ai.parse_intent("lock")
    assert r["intent"] == "lock" and r["source"] == "keywords"


def test_negated_unlock_refused_even_if_ai_says_unlock(fake_ai):
    fake_ai(chat=[{"intent": "unlock", "args": {}, "language": "en"}])
    assert ai.parse_intent("don't open the door")["intent"] == "unknown"


def test_language_priority(fake_ai):
    # Script in the text beats the model's guess
    fake_ai(chat=[{"intent": "lock", "args": {}, "language": "en"}])
    assert ai.parse_intent("दरवाज़ा बंद करो")["language"] == "hi"
    # Whisper's language hint beats the model's guess for romanised text
    fake_ai(chat=[{"intent": "lock", "args": {}, "language": "en"}])
    assert ai.parse_intent("bagilu muchu", language_hint="kn")["language"] == "kn"
    # Model language mapped from full names
    fake_ai(chat=[{"intent": "status", "args": {}, "language": "Hindi"}])
    assert ai.parse_intent("darwaza ka kya haal hai")["language"] == "hi"


def test_ai_disabled_uses_keywords():
    assert config.AI_ENABLED is False  # conftest sets AI_PROVIDER=none
    r = ai.parse_intent("darwaza kholo")
    assert (r["intent"], r["language"], r["source"]) == ("unlock", "hi", "keywords")


def test_transcribe_known_language(fake_ai):
    c = fake_ai(stt={None: ("दरवाजा बंद करो।", "hindi", -0.2)})
    assert ai.transcribe_bytes(b"audio", "audio/ogg; codecs=opus") == ("दरवाजा बंद करो।", "hi")
    assert c.audio.transcriptions.calls == [None]


def test_transcribe_urdu_retried_as_hindi(fake_ai):
    c = fake_ai(stt={None: ("دروازہ بند کرو", "urdu", -0.3), "hi": ("दरवाज़ा बंद करो", "hindi", -0.3)})
    assert ai.transcribe_bytes(b"audio") == ("दरवाज़ा बंद करो", "hi")
    assert c.audio.transcriptions.calls == [None, "hi"]


def test_transcribe_misdetected_picks_most_confident(fake_ai):
    c = fake_ai(stt={
        None: ("Baghi Lutere", "romanian", -1.2),
        "kn": ("ಬಾಗಿಲು ತೆರೆ", "kannada", -0.3),
        "hi": ("बागी लूटेरे", "hindi", -0.9),
        "en": ("Baggy looter", "english", -1.1),
    })
    assert ai.transcribe_bytes(b"audio") == ("ಬಾಗಿಲು ತೆರೆ", "kn")
    assert c.audio.transcriptions.calls == [None, "kn", "hi", "en"]
