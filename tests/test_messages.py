"""Every reply exists in kn/hi with the same {placeholders} as English."""

import string

import pytest

from messages import TEXTS, t


def fields(s):
    return {name for _, name, _, _ in string.Formatter().parse(s) if name}


@pytest.mark.parametrize("lang", ["kn", "hi"])
def test_all_keys_translated(lang):
    assert set(TEXTS[lang]) == set(TEXTS["en"])


@pytest.mark.parametrize("lang", ["kn", "hi"])
def test_placeholders_match(lang):
    for key, en in TEXTS["en"].items():
        assert fields(TEXTS[lang][key]) == fields(en), f"{lang}:{key}"


def test_fallback_to_english():
    assert t("locked", "fr") == TEXTS["en"]["locked"]
    assert t("unlocked", "kn", secs=10).startswith("🔓")
