import os

# Force mock pins, and keep tests off the real AI/Telegram, before config is imported.
# (Real env vars win over .env, so these override your keys during tests.)
os.environ["MOCK_HARDWARE"] = "true"
os.environ["AI_PROVIDER"] = "none"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["OWNER_TELEGRAM_IDS"] = ""
os.environ["VOICE_REPLIES"] = "false"     # no real Google TTS calls
os.environ["LIVENESS"] = "off"            # liveness has its own tests

import pytest

from hardware import Door, Hardware


@pytest.fixture
def hw():
    h = Hardware(mock=True)
    yield h
    h.close()


@pytest.fixture
def door(hw):
    d = Door(hw)
    yield d
    d.fail_safe()
