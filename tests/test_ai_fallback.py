"""Keyword (fallback) intent parser: English, Kannada, Hindi."""

import pytest

from ai import detect_language, fallback_parse


@pytest.mark.parametrize("text,intent", [
    ("status", "status"), ("Is the door locked?", "status"),
    ("unlock", "unlock"), ("open the door please", "unlock"),
    ("lock", "lock"), ("ok lock it", "lock"),
    ("logs", "logs"), ("who came today", "today"), ("list guests", "list_guests"),
    ("help", "help"), ("hi", "help"), ("", "help"),
    ("yes", "approve"), ("YES!", "approve"), ("ok", "approve"), ("👍", "approve"),
    ("let them in", "approve"), ("no", "deny"), ("Nope.", "deny"),
    ("don't let them in", "deny"), ("what's the weather", "unknown"),
])
def test_english(text, intent):
    assert fallback_parse(text)["intent"] == intent


@pytest.mark.parametrize("text,intent,lang", [
    ("ಒಳಗೆ ಬಿಡು", "approve", "kn"), ("ಹೌದು", "approve", "kn"), ("ಬೇಡ", "deny", "kn"),
    ("ಬಾಗಿಲು ತೆರೆ", "unlock", "kn"), ("ಲಾಕ್ ಮಾಡಿ", "lock", "kn"),
    ("ಅನ್‌ಲಾಕ್ ಮಾಡಿ", "unlock", "kn"), ("ಇಂದು ಯಾರು ಬಂದರು", "today", "kn"),
    ("andar aane do", "approve", "hi"), ("darwaza kholo", "unlock", "hi"), ("band karo", "lock", "hi"),
    ("हाँ", "approve", "hi"), ("नहीं", "deny", "hi"), ("दरवाजा खोलो", "unlock", "hi"),
    ("दरवाजा बंद करो", "lock", "hi"), ("आज कौन आया", "today", "hi"),
])
def test_kannada_hindi(text, intent, lang):
    r = fallback_parse(text)
    assert (r["intent"], r["language"]) == (intent, lang)


@pytest.mark.parametrize("text", ["don't open the door", "mat kholo", "never unlock"])
def test_negated_unlock_never_opens(text):
    assert fallback_parse(text)["intent"] != "unlock"


def test_guest_args():
    assert fallback_parse("add guest Ravi 5")["args"] == {"name": "Ravi", "hours": 5.0}
    assert fallback_parse("Add guest Ravi Kumar for 3 hours")["args"] == {"name": "Ravi Kumar", "hours": 3.0}
    assert fallback_parse("add guest Priya")["args"] == {"name": "Priya", "hours": None}
    assert fallback_parse("remove guest Ravi") == {
        "intent": "remove_guest", "args": {"name": "Ravi"}, "language": "en", "source": "keywords"}
    assert fallback_parse("enroll Abhinav")["args"] == {"name": "Abhinav"}


def test_detect_language():
    assert detect_language("hello") == "en"
    assert detect_language("ಹಲೋ") == "kn"
    assert detect_language("नमस्ते") == "hi"
    assert detect_language("darwaza kholo") == "hi"
    assert detect_language("olage bidi") == "kn"
