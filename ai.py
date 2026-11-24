"""
Turning owner messages (text or voice) into intents.

    transcribe_bytes(audio, content_type) -> (text, "en"|"kn"|"hi"|None)
    parse_intent(text, language_hint)   -> {"intent", "args", "language", "source"}

The AI provider is set in .env (AI_PROVIDER=groq|openai). Both speak the OpenAI
API, so the same code serves Groq (free: Whisper large-v3 + an open chat model)
and OpenAI (whisper-1 + gpt-4o-mini). Switching is a config change.

If the AI is off, out of quota, slow, or returns junk, `fallback_parse`
(keywords) answers instead, so the lock keeps working with no AI at all.

Intents: status, unlock, lock, logs, today, add_guest, remove_guest,
list_guests, approve, deny, enroll, help, unknown
"""

from __future__ import annotations

import json
import logging
import re
import threading

import config

log = logging.getLogger("ai")

INTENTS = (
    "status", "unlock", "lock", "logs", "today", "add_guest", "remove_guest",
    "list_guests", "approve", "deny", "enroll", "photo", "help", "assistant", "unknown",
)

_KANNADA = re.compile(r"[ಀ-೿]")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")

# Romanised words that give away the language ("darwaza kholo", "olage bidi").
_HI_ROMAN = {
    "karo", "kar", "kholo", "khol", "band", "haan", "haa", "han", "nahi", "nahin",
    "aane", "aaj", "kaun", "darwaza", "darwaja", "kya", "mat", "batao", "dikhao",
    "hatao", "jodo", "madad", "theek", "thik", "andar", "bhejo", "aaya", "abhi",
}
_KN_ROMAN = {
    "beda", "howdu", "haudu", "bidi", "bidu", "olage", "illa", "maadi", "madi",
    "tegi", "tege", "thegi", "muchu", "muchchu", "yaaru", "yaru", "indu", "bandru",
    "banda", "sahaya", "sari", "baagilu", "bagilu", "helu", "nodu",
}


def detect_language(text: str) -> str:
    if _KANNADA.search(text):
        return "kn"
    if _DEVANAGARI.search(text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    kn, hi = len(words & _KN_ROMAN), len(words & _HI_ROMAN)
    if kn > hi:
        return "kn"
    if hi:
        return "hi"
    return "en"


# --- yes / no ------------------------------------------------------------------
# A bare "yes"/"ok"/"no" must be the whole message, so "ok lock it" is a lock.

_YES_WORDS = {"y", "yes", "yeah", "yep", "yup", "ok", "okay", "k", "sure", "approve",
              "approved", "allow", "accept", "haan", "haa", "han", "ha", "ji",
              "howdu", "haudu", "sari", "👍", "✅",
              "हाँ", "हां", "हा", "जी", "ಹೌದು", "ಸರಿ", "ಹೂ"}
_NO_WORDS = {"n", "no", "nope", "nah", "deny", "denied", "reject", "decline", "refuse",
             "nahi", "nahin", "na", "mat", "beda", "illa", "👎", "❌",
             "नहीं", "नही", "ना", "मत", "ಬೇಡ", "ಇಲ್ಲ"}
_FILLER = {"please", "pls", "plz", "ji", "sir", "sure", "go", "ahead", "do", "it", "them",
           "him", "her", "in", "let", "thanks", "thank", "you", "karo", "maadi", "bro"}

_YES_PHRASES = [
    r"\blet (them|him|her|it|the visitor) in\b", r"\b(allow|approve|accept) (them|him|her|it)\b",
    r"\bandar aane do\b", r"\baane do\b", r"\bandar bhejo\b", r"\bolage bid(i|u)\b",
    "अंदर आने दो", "आने दो", "अंदर भेजो", "ठीक है", "ಒಳಗೆ ಬಿಡು", "ಒಳಗೆ ಬಿಡಿ", "ಒಳಗೆ ಬರಲಿ",
]
_NO_PHRASES = [
    r"\b(don'?t|do not|never) (let|allow)\b", r"\bkeep (them|him|her) out\b",
    r"\b(mat|nahi) aane do\b", r"\bolage bidbeda\b",
    "मत आने दो", "अंदर मत", "नहीं आने", "ಬಿಡಬೇಡ", "ಒಳಗೆ ಬಿಡಬೇಡಿ",
]

# --- commands, checked in order (first match wins) ---------------------------------

_RULES: list[tuple[str, list[str]]] = [
    ("add_guest", [r"\b(add|new|create)( a)? guest\b"]),
    ("remove_guest", [r"\b(remove|delete|cancel|revoke)( the)? guest\b"]),
    ("list_guests", [r"\b(list|show)( all| the)? guests?\b", r"\bguests?( list)?\??$"]),
    ("enroll", [r"\benrol+\b", r"\bregister\b"]),
    ("today", [r"\bwho (came|visited|come|has come)\b", r"\btoday\b", r"\bvisitors?\b",
               r"\baaj\b", r"\bindu\b", "आज", "ಇಂದು", "ಯಾರು ಬಂದ"]),
    ("logs", [r"\b(logs?|history|recent|activity|events?)\b", "लॉग", "इतिहास", "ಲಾಗ್", "ಇತಿಹಾಸ"]),
    ("help", [r"^(hi|hello|hey|start|menu)\b", r"\b(help|commands?)\b", r"\bmadad\b",
              r"\bsahaya\b", "मदद", "सहायता", "ಸಹಾಯ"]),
    ("photo", [r"\b(photo|picture|pic|snap|snapshot|selfie)\b", r"\bcamera (view|image)\b",
               "ಫೋಟೋ", "ಚಿತ್ರ", "फोटो", "फ़ोटो", "तस्वीर"]),
    ("status", [r"\bstatus\b", r"\bstate\b", r"^(is|was|are) (the |it )?(door )?", r"\bcheck\b",
                r"\bkya haal\b", r"\bsthiti\b", "स्थिति", "हालत", "ಸ್ಥಿತಿ"]),
    ("unlock", [r"\bunlock\b", r"\bopen\b", r"\bkhol(o| do)?\b", r"\bteg(i|e)\b", r"\bthegi\b",
                "खोलो", "खोल", "अनलॉक", "ತೆರೆ", "ತೆಗೆ", "ಅನ್‌ಲಾಕ್", "ಅನ್ಲಾಕ್"]),
    ("lock", [r"\block\b", r"\bclose\b", r"\bshut\b", r"\bband\b", r"\bmuch(u|chu)\b",
              "बंद", "लॉक", "ಮುಚ್ಚು", "ಮುಚ್ಚಿ", "ಲಾಕ್"]),
]

# "don't open" must never unlock the door.
_NEGATION = [r"\b(don'?t|do not|never|mat|nahi|na)\b", "मत", "नहीं", "ಬೇಡ", "ಬೇಡಿ"]


def _matches(text: str, patterns: list[str]) -> bool:
    for p in patterns:
        if p.isascii():  # Latin: regex with word boundaries
            if re.search(p, text):
                return True
        elif p in text:  # Kannada / Devanagari: plain substring
            return True
    return False


def _normalise(text: str) -> str:
    t = text.replace("’", "'").replace("‘", "'").lower()
    return re.sub(r"\s+", " ", t).strip()


def _is_bare(words: list[str], vocab: set[str]) -> bool:
    return bool(words) and words[0] in vocab and all(w in vocab or w in _FILLER for w in words[1:])


def _after(keyword_regex: str, original: str) -> str:
    m = re.search(keyword_regex + r"\s*(.*)$", original, re.IGNORECASE)
    return m.group(m.lastindex).strip(" .,:;!?\"'") if m else ""


def _guest_args(original: str) -> dict:
    rest = _after(r"\bguest", original)
    m = re.match(r"^(?P<name>.+?)(?:\s+(?:for\s+)?(?P<hours>\d+(?:\.\d+)?)\s*"
                 r"(?:h|hr|hrs|hour|hours)?)?$", rest, re.IGNORECASE)
    if not m:
        return {"name": "", "hours": None}
    hours = float(m.group("hours")) if m.group("hours") else None
    return {"name": m.group("name").strip(), "hours": hours}


def fallback_parse(text: str) -> dict:
    """Keyword parser: always works, no network needed."""
    language = detect_language(text)
    t = _normalise(text)
    # Split on spaces, not \w: Indic vowel signs aren't \w, so a regex would
    # cut "हाँ" or "ಬೇಡ" in half.
    words = [w.strip(".,!?;:\"'()।") for w in t.split()]
    words = [w for w in words if w]

    def result(intent: str, **args) -> dict:
        return {"intent": intent, "args": args, "language": language, "source": "keywords"}

    if not t:
        return result("help")

    # yes / no answers (to a pending visitor) come first
    if _is_bare(words, _NO_WORDS) or _matches(t, _NO_PHRASES):
        return result("deny")
    if _is_bare(words, _YES_WORDS) or _matches(t, _YES_PHRASES):
        return result("approve")

    for intent, patterns in _RULES:
        if not _matches(t, patterns):
            continue
        if intent == "add_guest":
            return result("add_guest", **_guest_args(text))
        if intent == "remove_guest":
            return result("remove_guest", name=_after(r"\bguest", text))
        if intent == "enroll":
            return result("enroll", name=_after(r"\b(enrol+|register)", text))
        if intent == "unlock" and _matches(t, _NEGATION):
            return result("unknown", blocked="negated")  # never open the door
        return result(intent)

    return result("unknown")


# =====================================================================================
# AI layer (Groq or OpenAI, via the OpenAI SDK)
# =====================================================================================

class AIUnavailable(RuntimeError):
    pass


_client = None
_lock = threading.Lock()
_chosen: dict[str, str] = {}          # "chat" / "stt" -> model id
_available: set[str] | None = None    # model ids on this account (None = unknown)


def enabled() -> bool:
    return config.AI_ENABLED


def _get_client():
    global _client
    if not config.AI_ENABLED:
        raise AIUnavailable(f"AI_PROVIDER={config.AI_PROVIDER} has no API key")
    with _lock:
        if _client is None:
            from openai import OpenAI

            _client = OpenAI(api_key=config.AI_API_KEY, base_url=config.AI_BASE_URL,
                             timeout=config.AI_TIMEOUT_SECONDS, max_retries=1)
        return _client


def _explain(e: Exception) -> str:
    """Short, actionable reason for logs."""
    status = getattr(e, "status_code", None)
    if status == 401:
        return f"API key rejected (401): check {config.AI_PROVIDER.upper()}_API_KEY in .env"
    if status == 429:
        return "rate limit / quota reached (429)"
    if status == 404:
        return f"model not found (404): set AI_CHAT_MODEL / AI_STT_MODEL in .env ({e})"
    name = type(e).__name__
    if "Timeout" in name:
        return f"timed out after {config.AI_TIMEOUT_SECONDS:g}s"
    if "Connection" in name:
        return "no connection to the AI server"
    return f"{name}: {str(e)[:200]}"


def _pick_model(kind: str) -> str:
    """First preferred model this account actually has (Groq's list changes often)."""
    global _available
    with _lock:
        if kind in _chosen:
            return _chosen[kind]
    prefs = {"chat": config.AI_CHAT_MODELS, "stt": config.AI_STT_MODELS,
             "vision": config.AI_VISION_MODELS, "agent": config.AI_AGENT_MODELS}[kind]
    if not prefs:
        return ""
    chosen = prefs[0]
    if len(prefs) > 1:  # a forced model (AI_*_MODEL) or OpenAI: no need to look
        if _available is None:
            try:
                _available = {m.id for m in _get_client().models.list()}
            except Exception as e:  # noqa: BLE001
                log.warning("could not list %s models (%s); trying %s", config.AI_PROVIDER, _explain(e), chosen)
        if _available:
            chosen = (next((m for m in prefs if m in _available), "")
                      or (_any_model(kind) if kind in ("chat", "stt") else "") or prefs[0])
    with _lock:
        _chosen[kind] = chosen
    return chosen


def _any_model(kind: str) -> str:
    skip = ("whisper", "guard", "tts", "embed", "orpheus", "playai", "compound", "vision", "distil")
    for m in sorted(_available or ()):
        if kind == "stt" and "whisper" in m:
            return m
        if kind == "chat" and not any(s in m for s in skip):
            return m
    return ""


def check() -> None:
    """Log which provider/models will be used (run once at startup, in background)."""
    if not config.AI_ENABLED:
        log.info("AI off (AI_PROVIDER=%s): keyword parser only, voice notes disabled", config.AI_PROVIDER)
        return
    try:
        _get_client().models.list()
    except Exception as e:  # noqa: BLE001
        log.error("AI %s not reachable: %s — keyword parser will be used", config.AI_PROVIDER, _explain(e))
        return
    log.info("AI ready: %s | chat=%s | speech=%s | assistant=%s | vision=%s", config.AI_PROVIDER,
             _pick_model("chat"), _pick_model("stt"), _pick_model("agent") or "-",
             _pick_model("vision") or "-")


def vision_enabled() -> bool:
    return config.AI_ENABLED and bool(config.AI_VISION_MODELS)


_LANG_NAMES = {"en": "English", "kn": "Kannada (ಕನ್ನಡ script)", "hi": "Hindi (देवनागरी script)"}

VISION_PROMPT = (
    "This photo is from a home's front-door camera. In ONE short sentence (max 20 words) "
    "describe only what is clearly visible about the person or people: rough age group, "
    "clothing, anything they carry (parcel, delivery bag, tools, uniform). Never guess names "
    "or identity. If nobody is visible, say so. Write the sentence in {language}.")


def describe_image(image_path, lang: str = "en") -> str | None:
    """One-line AI description of a door photo, or None if vision is off / fails."""
    if not vision_enabled():
        return None
    import base64

    import cv2

    try:
        img = cv2.imread(str(image_path))
        if img is None:
            return None
        if img.shape[1] > 640:
            img = cv2.resize(img, (640, int(img.shape[0] * 640 / img.shape[1])))
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        url = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
        model = _pick_model("vision")
        kwargs = {"model": model, "temperature": 0, "max_completion_tokens": 200,
                  "messages": [{"role": "user", "content": [
                      {"type": "text", "text": VISION_PROMPT.format(language=_LANG_NAMES.get(lang, "English"))},
                      {"type": "image_url", "image_url": {"url": url}}]}]}
        if "qwen" in model:
            kwargs["reasoning_effort"] = "none"  # 18 s -> under 1 s, same answer
        try:
            r = _get_client().chat.completions.create(**kwargs)
        except Exception as e:
            if "reasoning" not in str(e).lower():
                raise
            kwargs.pop("reasoning_effort", None)
            r = _get_client().chat.completions.create(**kwargs)
        text = (r.choices[0].message.content or "").strip().strip('"')
        return text[:300] or None
    except Exception as e:  # noqa: BLE001
        log.warning("visitor description failed: %s", _explain(e))
        return None


# --- voice notes ---------------------------------------------------------------------

MAX_AUDIO_BYTES = 20 * 1024 * 1024
_EXT = {"audio/ogg": "ogg", "audio/opus": "ogg", "audio/mpeg": "mp3", "audio/mp3": "mp3",
        "audio/mp4": "m4a", "audio/aac": "m4a", "audio/x-m4a": "m4a", "audio/wav": "wav",
        "audio/x-wav": "wav", "audio/webm": "webm", "audio/flac": "flac"}
_WHISPER_LANG = {"english": "en", "kannada": "kn", "hindi": "hi", "en": "en", "kn": "kn", "hi": "hi"}
# Whisper often mislabels short Indian-language clips (Hindi -> Urdu script, Kannada ->
# Telugu/Tamil). Re-run with the closest owner language to get the right script.
_RETRY_AS = {"urdu": "hi", "ur": "hi", "punjabi": "hi", "pa": "hi", "marathi": "hi", "mr": "hi",
             "nepali": "hi", "ne": "hi", "telugu": "kn", "te": "kn", "tamil": "kn", "ta": "kn",
             "malayalam": "kn", "ml": "kn"}


def _whisper(audio: bytes, content_type: str, language: str | None) -> tuple[str, str, float]:
    """-> (text, detected language name, confidence = mean segment avg_logprob)."""
    base_type = content_type.split(";")[0].strip().lower()
    filename = f"voice.{_EXT.get(base_type, 'ogg')}"
    kwargs = {"model": _pick_model("stt"), "file": (filename, audio, base_type or "audio/ogg"),
              "response_format": "verbose_json", "temperature": 0}
    if language:
        kwargs["language"] = language
    r = _get_client().audio.transcriptions.create(**kwargs)
    scores = []
    for seg in getattr(r, "segments", None) or []:
        lp = seg.get("avg_logprob") if isinstance(seg, dict) else getattr(seg, "avg_logprob", None)
        if lp is not None:
            scores.append(float(lp))
    confidence = sum(scores) / len(scores) if scores else -9.0
    return ((getattr(r, "text", "") or "").strip(), (getattr(r, "language", "") or "").lower(),
            confidence)


def transcribe_bytes(audio: bytes, content_type: str = "audio/ogg") -> tuple[str, str | None]:
    text, detected, _ = _whisper(audio, content_type, None)
    lang = _WHISPER_LANG.get(detected)
    if lang is None:
        # Not one of the owner's languages: short clips are often misdetected
        # ("ಬಾಗಿಲು ತೆರೆ" -> Romanian). Re-run as the likely language(s) and keep the
        # transcript Whisper is most confident about.
        candidates = [_RETRY_AS[detected]] if detected in _RETRY_AS else ["kn", "hi", "en"]
        log.info("whisper heard '%s'; re-transcribing as %s", detected or "?", "/".join(candidates))
        best = max((_whisper(audio, content_type, c) + (c,) for c in candidates), key=lambda x: x[2])
        text, lang = best[0], best[3]
    lang = _script_language(text) or lang
    log.info('voice note (%s, %d KB) -> "%s" [%s]', detected or "?", len(audio) // 1024, text[:80], lang)
    return text, lang


# --- text -> intent --------------------------------------------------------------------

SYSTEM_PROMPT = """You parse commands for FaceKey, a smart door lock its owner controls over Telegram.
The owner writes or speaks English, Kannada or Hindi (native script or romanised, often mixed).
Reply with ONLY a JSON object: {"intent": "<intent>", "args": {}, "language": "en|kn|hi"}

Intents:
- status: is the door locked/open, is anyone at the door
- unlock: open/unlock the door now
- lock: lock/close the door now
- logs: recent activity, history
- today: who came today, today's visitors
- add_guest: temporary guest access. args {"name": string, "hours": number or null}
- remove_guest: args {"name": string}
- list_guests: show guests
- approve: YES to a visitor waiting at the door ("yes", "ok let them in", "ಒಳಗೆ ಬಿಡು", "andar aane do", "हाँ")
- deny: NO to a waiting visitor ("no", "don't let them in", "ಬೇಡ", "mat aane do", "नहीं")
- enroll: register a new person's face. args {"name": string}
- photo: send a photo / picture of the door camera now ("send me a photo", "ಫೋಟೋ ಕಳುಹಿಸು", "photo bhejo")
- help: greetings, "what can you do"
- assistant: any other request about the lock that needs thinking or several steps: questions
  about history or counts ("how many times did Ravi come this week?", "was the door opened
  last night?"), who/what is at the door and describing them, recurring access ("the maid can
  come Mon-Sat 8-10 am"), several actions in one message, changing settings, general questions
- unknown: unrelated chit-chat or nonsense

Rules:
- SAFETY: never "unlock" for a negative, hypothetical or unclear message ("don't open",
  "should I open?"): use "unknown", or "status" for questions like "is it open?".
  Polite requests ARE commands: "can you open the door for me?", "please open" -> unlock.
- language: "kn" Kannada (ಕನ್ನಡ or romanised "bagilu tegi"), "hi" Hindi (हिन्दी or
  romanised "darwaza kholo"), else "en".
- name: just the person's name, in ENGLISH letters, no suffixes or relations
  ("ರವಿಗೆ" -> "Ravi", "अमित को" -> "Amit", "my sister Ananya's face" -> "Ananya").
- hours: a number ("2 days" -> 48, "30 minutes" -> 0.5).

Examples:
"ರವಿಗೆ 3 ಗಂಟೆ ಅತಿಥಿ ಪ್ರವೇಶ ಕೊಡು" -> {"intent":"add_guest","args":{"name":"Ravi","hours":3},"language":"kn"}
"Priya ko guest list se hata do" -> {"intent":"remove_guest","args":{"name":"Priya"},"language":"hi"}
"how many times did Ravi come this week?" -> {"intent":"assistant","args":{},"language":"en"}"""


def _script_language(text: str) -> str | None:
    if _KANNADA.search(text):
        return "kn"
    if _DEVANAGARI.search(text):
        return "hi"
    return None


def _validate(data, source: str) -> dict:
    if not isinstance(data, dict):
        raise ValueError("AI reply is not a JSON object")
    intent = str(data.get("intent", "")).strip().lower()
    if intent not in INTENTS:
        raise ValueError(f"AI returned unknown intent {intent!r}")
    raw = data.get("args") if isinstance(data.get("args"), dict) else {}
    args: dict = {}
    if intent in ("add_guest", "remove_guest", "enroll"):
        args["name"] = str(raw.get("name") or "").strip()[:40]
    if intent == "add_guest":
        try:
            args["hours"] = float(raw["hours"]) if raw.get("hours") not in (None, "") else None
        except (TypeError, ValueError):
            args["hours"] = None
    lang = str(data.get("language", "en")).strip().lower()
    lang = {"kannada": "kn", "hindi": "hi", "english": "en"}.get(lang, lang)
    return {"intent": intent, "args": args, "language": lang if lang in ("en", "kn", "hi") else "en",
            "source": source}


def _llm_parse(text: str) -> dict:
    model = _pick_model("chat")
    kwargs = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": text[:500]}],
        "response_format": {"type": "json_object"},
        "temperature": 0,
        "max_completion_tokens": 800,
    }
    if "gpt-oss" in model:
        kwargs["reasoning_effort"] = "low"  # fast: this is a tiny classification task
    r = _get_client().chat.completions.create(**kwargs)
    content = (r.choices[0].message.content or "").strip()
    return _validate(json.loads(content), f"{config.AI_PROVIDER}:{model}")


def parse_intent(text: str, language_hint: str | None = None) -> dict:
    """AI first, keywords as the safety net. Never raises."""
    fallback = fallback_parse(text)
    script = _script_language(text)

    def finish(result: dict, ai_language: str | None = None) -> dict:
        # Script in the text is certain; then Whisper's guess; then the AI's / keywords'.
        result["language"] = script or language_hint or ai_language or result["language"]
        return result

    if not config.AI_ENABLED or not text.strip():
        return finish(fallback)
    try:
        result = _llm_parse(text)
    except Exception as e:  # noqa: BLE001
        log.warning("AI parse failed (%s) — using keyword parser", _explain(e))
        return finish(fallback)

    # Belt and braces: a negated "open" never unlocks, whatever the model says.
    if result["intent"] == "unlock" and _matches(_normalise(text), _NEGATION):
        log.warning('AI said unlock for negated text "%s" — refusing', text[:80])
        result["intent"], result["args"] = "unknown", {"blocked": "negated"}
    return finish(result, result["language"])
