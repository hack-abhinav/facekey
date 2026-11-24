"""
Text -> speech for voice-note replies.

gTTS (Google Translate's voice: free, no key, needs internet) speaks Kannada,
Hindi and English. The MP3 it returns is converted to OGG/Opus with PyAV, so
Telegram shows it as a real voice note (waveform, speed control). If the
conversion fails, the MP3 is sent instead (still plays).
"""

from __future__ import annotations

import io
import logging
import re

log = logging.getLogger("tts")


def _require_tls_verification() -> None:
    """gTTS 2.5 sends its HTTPS requests with verify=False (certificate checks off).
    A door lock shouldn't talk to anything unverified, so make requests always verify.
    Nothing else in FaceKey turns verification off, so this only changes gTTS."""
    import requests

    if getattr(requests.Session.send, "_facekey_verified", False):
        return
    original = requests.Session.send

    def send(self, request, **kwargs):
        if kwargs.get("verify") is False:
            kwargs["verify"] = True
        return original(self, request, **kwargs)

    send._facekey_verified = True
    requests.Session.send = send


_require_tls_verification()

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍←-⇿]")


def clean_for_speech(text: str, limit: int = 450) -> str:
    """Strip *bold*, emoji and bullets; read dashes naturally; keep it short."""
    t = re.sub(r"\*([^*\n]+)\*", r"\1", text)
    t = _EMOJI.sub("", t)
    t = t.replace("–", " to ").replace("—", ", ").replace("•", ", ").replace("·", ", ")
    t = re.sub(r"[_<>#`|]", " ", t)
    lines = [ln.strip(" ,") for ln in t.splitlines() if ln.strip(" ,")]
    t = re.sub(r"\s+", " ", ". ".join(lines)).strip(" ,")
    t = re.sub(r"([.!?।])\.", r"\1", t)  # no double full stops
    if len(t) > limit:
        cut = max(t.rfind(".", 0, limit), t.rfind("।", 0, limit), t.rfind("?", 0, limit))
        t = t[: cut + 1] if cut > limit // 2 else t[:limit]
    return t


def mp3_to_ogg_opus(mp3: bytes) -> bytes:
    import av

    src = av.open(io.BytesIO(mp3))
    out_buf = io.BytesIO()
    out = av.open(out_buf, mode="w", format="ogg")
    stream = out.add_stream("libopus", rate=48000)
    stream.layout = "mono"
    resampler = av.AudioResampler(format="s16", layout="mono", rate=48000)
    for frame in src.decode(audio=0):
        for f in resampler.resample(frame):
            for packet in stream.encode(f):
                out.mux(packet)
    for f in resampler.resample(None):
        for packet in stream.encode(f):
            out.mux(packet)
    for packet in stream.encode(None):
        out.mux(packet)
    out.close()
    src.close()
    return out_buf.getvalue()


def synthesize(text: str, lang: str = "en") -> tuple[bytes, str, str] | None:
    """-> (audio_bytes, filename, mime) or None if there's nothing to say / TTS failed."""
    spoken = clean_for_speech(text)
    if not spoken:
        return None
    try:
        from gtts import gTTS

        buf = io.BytesIO()
        if lang in ("kn", "hi"):
            gTTS(spoken, lang=lang).write_to_fp(buf)
        else:
            gTTS(spoken, lang="en", tld="co.in").write_to_fp(buf)  # Indian English voice
    except Exception as e:  # noqa: BLE001
        log.error("text-to-speech failed (%s) — sending text only", str(e)[:150])
        return None
    mp3 = buf.getvalue()
    try:
        return mp3_to_ogg_opus(mp3), "reply.ogg", "audio/ogg"
    except Exception as e:  # noqa: BLE001
        log.warning("OGG conversion failed (%s) — sending MP3", str(e)[:120])
        return mp3, "reply.mp3", "audio/mpeg"
