"""
FaceKey configuration.

Everything comes from environment variables, loaded from a `.env` file next to
this file. Nothing secret is hard-coded here — copy `.env.example` to `.env`
and fill it in.

Moving from the Mac to the Pi is a config change only:
    MOCK_HARDWARE=false
    CAMERA=picamera
(or leave both on `auto`, which picks the right value by detecting a Pi).
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # real environment variables still win over .env

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def _str(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _bool(name: str, default: bool) -> bool:
    raw = _str(name).lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    return default


def _int(name: str, default: int) -> int:
    raw = _str(name)
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = _str(name)
    return float(raw) if raw else default


def _is_raspberry_pi() -> bool:
    try:
        model = Path("/proc/device-tree/model").read_text(errors="ignore")
    except OSError:
        return False
    return "raspberry pi" in model.lower()


ON_PI = _is_raspberry_pi()

# --- Mode -------------------------------------------------------------------
# MOCK_HARDWARE: true | false | auto (auto = mock everywhere except on a Pi)
_mock_raw = _str("MOCK_HARDWARE", "auto").lower()
MOCK_HARDWARE: bool = (not ON_PI) if _mock_raw in ("", "auto") else _mock_raw in _TRUE

# CAMERA: webcam | picamera | auto (auto = picamera on a Pi, webcam elsewhere)
_cam_raw = _str("CAMERA", "auto").lower()
CAMERA: str = ("picamera" if ON_PI else "webcam") if _cam_raw in ("", "auto") else _cam_raw
WEBCAM_INDEX = _int("WEBCAM_INDEX", 0)
CAMERA_ROTATE = _int("CAMERA_ROTATE", 0)  # 0 / 90 / 180 / 270 if the camera is mounted turned
CAMERA_WIDTH = _int("CAMERA_WIDTH", 640)
CAMERA_HEIGHT = _int("CAMERA_HEIGHT", 480)

# --- Picture quality ---------------------------------------------------------------
# enhance.py: brighten a too-dark face for recognition; snapshots also get contrast +
# sharpening (that part looks better to people but hurts face matching).
CAMERA_ENHANCE = _bool("CAMERA_ENHANCE", True)
ENHANCE_CONTRAST = _float("ENHANCE_CONTRAST", 2.0)  # snapshots: CLAHE clip limit; 0 = off
ENHANCE_SHARPEN = _float("ENHANCE_SHARPEN", 0.5)    # snapshots: unsharp-mask amount; 0 = off
# Pi camera sensor/ISP settings (ignored by the webcam and by sensors that lack them).
CAMERA_SHARPNESS = _float("CAMERA_SHARPNESS", 1.0)  # libcamera Sharpness, 1.0 = stock
CAMERA_EV = _float("CAMERA_EV", 0.0)                # exposure compensation; +0.5..+1 for a backlit door
# Longest exposure the Pi camera may use when it's dark. Video mode caps it at 33 ms
# (30 fps), but recognition runs at ~6 fps, so 100 ms gathers 3x the light for free.
# Lower it if moving faces come out blurred.
CAMERA_MAX_EXPOSURE_MS = _float("CAMERA_MAX_EXPOSURE_MS", 100)
# Camera Module 3 only: 0 = autofocus. A distance in cm locks focus there instead;
# autofocus hunts and gives up in the dark, a fixed ~50 cm (the wake distance) doesn't.
CAMERA_FOCUS_CM = _float("CAMERA_FOCUS_CM", 0)

LOG_LEVEL = _str("LOG_LEVEL", "INFO").upper()

# --- GPIO pins (BCM numbering) ---------------------------------------------
PIN_TRIG = _int("PIN_TRIG", 5)
PIN_ECHO = _int("PIN_ECHO", 6)
PIN_RELAY = _int("PIN_RELAY", 17)
PIN_GREEN_LED = _int("PIN_GREEN_LED", 27)
PIN_RED_LED = _int("PIN_RED_LED", 22)
PIN_BUZZER = _int("PIN_BUZZER", 23)
PIN_EXIT_BUTTON = _int("PIN_EXIT_BUTTON", 24)

RELAY_ACTIVE_LOW = _bool("RELAY_ACTIVE_LOW", True)    # your relay board: LOW = relay ON
# Active-low only: switch the relay OFF by letting go of the pin instead of driving
# it to 3.3 V, which many 5 V relay boards still read as ON (relay never releases).
RELAY_OPEN_DRAIN = _bool("RELAY_OPEN_DRAIN", True)
BUZZER_ACTIVE_LOW = _bool("BUZZER_ACTIVE_LOW", False)  # most active buzzers are active-high

# --- Door / sensor timing ---------------------------------------------------
UNLOCK_SECONDS = _float("UNLOCK_SECONDS", 10)
# 12 V solenoids overheat if held open for long, so cap every unlock.
MAX_UNLOCK_SECONDS = _float("MAX_UNLOCK_SECONDS", 30)
DISTANCE_THRESHOLD_CM = _float("DISTANCE_THRESHOLD_CM", 50)
SENSOR_MAX_DISTANCE_CM = _float("SENSOR_MAX_DISTANCE_CM", 200)
CAMERA_ACTIVE_SECONDS = _float("CAMERA_ACTIVE_SECONDS", 15)

# --- Face recognition (Phase 4) --------------------------------------------
FACE_TOLERANCE = _float("FACE_TOLERANCE", 0.5)     # lower = stricter (face_recognition distance)
# Detection runs on a downscaled frame for speed; the face is then encoded from the
# full-resolution frame, so the 128-number fingerprint comes from real detail.
# 0.5 with no upsampling costs about the same as the old 0.25 + 1x upsample, but the
# detector sees real pixels instead of interpolated ones.
FRAME_SCALE = _float("FRAME_SCALE", 0.5)           # downscale frames before detection (speed)
DETECT_UPSAMPLE = _int("DETECT_UPSAMPLE", 0)       # 1 = find smaller/farther faces, ~4x slower
# No face at FRAME_SCALE? Look once more at this larger scale before giving up. The
# camera only runs when someone is within wake distance, so "no face" is usually a
# miss (dark, slightly far). Pi 4: 55 ms at 0.5, +~90 ms for the retry. 0 = off.
DETECT_RETRY_SCALE = _float("DETECT_RETRY_SCALE", 0.8)
ENROLL_SCALE = _float("ENROLL_SCALE", 0.5)         # less downscaling when enrolling (quality)
MAX_FPS = _float("MAX_FPS", 5)                     # recognition rate cap while the camera is on
CONFIRM_FRAMES = _int("CONFIRM_FRAMES", 2)         # same known face N frames in a row -> unlock
UNKNOWN_FRAMES = _int("UNKNOWN_FRAMES", 3)         # unknown face N frames in a row -> visitor
ENROLL_SAMPLES = _int("ENROLL_SAMPLES", 5)         # encodings captured per new person
ENROLL_TIMEOUT_MINUTES = _float("ENROLL_TIMEOUT_MINUTES", 10)
NOTIFY_KNOWN_FACES = _bool("NOTIFY_KNOWN_FACES", True)  # Telegram note when someone known enters

# --- Visitor approval / alarm (Phase 5) ------------------------------------
APPROVAL_TIMEOUT_SECONDS = _float("APPROVAL_TIMEOUT_SECONDS", 120)
MAX_FAILED_ATTEMPTS = _int("MAX_FAILED_ATTEMPTS", 3)
FAILED_ATTEMPTS_WINDOW_SECONDS = _float("FAILED_ATTEMPTS_WINDOW_SECONDS", 60)
ALARM_SECONDS = _float("ALARM_SECONDS", 10)
SNAPSHOT_RETENTION_HOURS = _float("SNAPSHOT_RETENTION_HOURS", 24)

# --- Liveness (anti-spoofing) ------------------------------------------------
# blink: person must blink once (needs ~8+ fps: Pi 4/5, Mac)
# turn:  person must turn their head a little (works at low fps: Pi Zero 2 W)
# off:   face match alone opens the door
LIVENESS = _str("LIVENESS", "blink").lower()
LIVENESS_SECONDS = _float("LIVENESS_SECONDS", 6)
BLINK_EAR_CLOSED = _float("BLINK_EAR_CLOSED", 0.21)  # eye aspect ratio below this = eyes shut
BLINK_EAR_OPEN = _float("BLINK_EAR_OPEN", 0.25)      # above this = eyes open

# --- Voice replies & vision (Phase 5+) -----------------------------------------
VOICE_REPLIES = _bool("VOICE_REPLIES", True)         # answer voice notes with a voice note
DESCRIBE_VISITORS = _bool("DESCRIBE_VISITORS", True)  # AI one-line description of visitors
AI_VISION_MODELS_RAW = _str("AI_VISION_MODEL")
AI_AGENT_MODEL_RAW = _str("AI_AGENT_MODEL")

# --- Telegram bot (Phase 2) --------------------------------------------------
# Create a bot with @BotFather in Telegram, paste its token here.
TELEGRAM_BOT_TOKEN = _str("TELEGRAM_BOT_TOKEN")


def _ids(raw: str) -> list[int]:
    out = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            out.append(int(part))
    return out


# Numeric Telegram user IDs allowed to command the lock (comma-separated).
# Leave empty, message your bot, and FaceKey replies with your ID.
OWNER_TELEGRAM_IDS: list[int] = _ids(_str("OWNER_TELEGRAM_IDS"))
# Messages older than this (sent while FaceKey was offline) are never executed.
STALE_MESSAGE_SECONDS = _float("STALE_MESSAGE_SECONDS", 120)

# --- AI keys (Phase 3) -----------------------------------------------------------
OPENAI_API_KEY = _str("OPENAI_API_KEY")
GROQ_API_KEY = _str("GROQ_API_KEY")
FIREBASE_KEY_PATH = _str("FIREBASE_KEY_PATH")

# AI_PROVIDER: groq | openai | none | auto (auto = groq if GROQ_API_KEY, else
# openai if OPENAI_API_KEY, else none -> keyword parser only, no voice notes).
_ai_raw = _str("AI_PROVIDER", "auto").lower()
if _ai_raw in ("", "auto"):
    AI_PROVIDER = "groq" if GROQ_API_KEY else ("openai" if OPENAI_API_KEY else "none")
else:
    AI_PROVIDER = _ai_raw

AI_PROVIDERS = {
    # base_url, key, default chat models (first available wins), default speech models
    "groq": ("https://api.groq.com/openai/v1", GROQ_API_KEY,
             ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.6-27b",
              "llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
             ["whisper-large-v3", "whisper-large-v3-turbo"]),
    "openai": (None, OPENAI_API_KEY, ["gpt-4o-mini"], ["whisper-1"]),
}
AI_BASE_URL, AI_API_KEY, _chat_defaults, _stt_defaults = AI_PROVIDERS.get(
    AI_PROVIDER, (None, "", [], []))
# Set these to force a model; otherwise FaceKey picks the first one your account has.
AI_CHAT_MODELS = [_str("AI_CHAT_MODEL")] if _str("AI_CHAT_MODEL") else _chat_defaults
AI_STT_MODELS = [_str("AI_STT_MODEL")] if _str("AI_STT_MODEL") else _stt_defaults
AI_TIMEOUT_SECONDS = _float("AI_TIMEOUT_SECONDS", 12)
AI_ENABLED = AI_PROVIDER in AI_PROVIDERS and bool(AI_API_KEY)
# Vision (describe visitors) and agent (tool-using assistant) models, first available wins.
AI_VISION_MODELS = ([AI_VISION_MODELS_RAW] if AI_VISION_MODELS_RAW else
                    {"groq": ["qwen/qwen3.8-27b", "meta-llama/llama-4-scout-17b-16e-instruct"],
                     "openai": ["gpt-4o-mini"]}.get(AI_PROVIDER, []))
AI_AGENT_MODELS = ([AI_AGENT_MODEL_RAW] if AI_AGENT_MODEL_RAW else
                   {"groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
                    "openai": ["gpt-4o-mini"]}.get(AI_PROVIDER, []))

# --- Local debug web server -------------------------------------------------------
# Only for /health and the mock-mode simulator endpoint; Telegram needs no public
# URL, so it listens on localhost only. (Port 5000 is AirPlay on macOS.)
FLASK_HOST = _str("FLASK_HOST", "127.0.0.1")
# To watch the door panel from your laptop while FaceKey runs on the Pi:
# FLASK_HOST=0.0.0.0 plus a PANEL_KEY, then open http://<pi-ip>:8000/panel?key=<PANEL_KEY>
PANEL_KEY = _str("PANEL_KEY")
FLASK_PORT = _int("FLASK_PORT", 8000)

# --- Local files -------------------------------------------------------------
DATA_DIR = BASE_DIR / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
FACES_DIR = DATA_DIR / "faces"
ENCODINGS_FILE = DATA_DIR / "encodings.json"
LOCAL_DB_FILE = DATA_DIR / "local_db.json"


def ensure_dirs() -> None:
    for d in (DATA_DIR, SNAPSHOT_DIR, FACES_DIR):
        d.mkdir(parents=True, exist_ok=True)


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s.%(msecs)03d %(levelname)-5s %(name)-9s| %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    # HTTP client libraries log every request at INFO; our own logs say more.
    for noisy in ("httpx", "httpx2", "httpcore", "openai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def summary() -> str:
    """Human-readable config overview. Never prints secret values."""

    def present(v: str) -> str:
        return "set" if v else "MISSING"

    return "\n".join(
        [
            f"  platform      : {'Raspberry Pi' if ON_PI else sys.platform}",
            f"  mock hardware : {MOCK_HARDWARE}",
            f"  camera        : {CAMERA} {CAMERA_WIDTH}x{CAMERA_HEIGHT}"
            f"{', enhance on' if CAMERA_ENHANCE else ''}",
            f"  pins (BCM)    : trig={PIN_TRIG} echo={PIN_ECHO} relay={PIN_RELAY}"
            f"{' (active-low)' if RELAY_ACTIVE_LOW else ''} green={PIN_GREEN_LED}"
            f" red={PIN_RED_LED} buzzer={PIN_BUZZER} button={PIN_EXIT_BUTTON}",
            f"  unlock        : {UNLOCK_SECONDS:g}s (max {MAX_UNLOCK_SECONDS:g}s), "
            f"wake under {DISTANCE_THRESHOLD_CM:g} cm",
            f"  telegram      : token={present(TELEGRAM_BOT_TOKEN)} "
            f"owners={OWNER_TELEGRAM_IDS or 'NONE (setup mode)'}",
            f"  ai            : {AI_PROVIDER if AI_ENABLED else 'off (keyword parser only)'}"
            f"{'' if AI_ENABLED or AI_PROVIDER == 'none' else ' — API key MISSING'}",
            f"  firebase      : {FIREBASE_KEY_PATH or 'not set (local JSON fallback)'}",
            f"  debug server  : http://{FLASK_HOST}:{FLASK_PORT}",
        ]
    )
