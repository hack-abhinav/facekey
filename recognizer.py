"""
Face recognition with face_recognition (dlib) + OpenCV.

    store = FaceStore()                    # known faces, data/encodings.json
    rec = Recognizer(store)
    faces = rec.recognize(frame)           # list[Face], best match per face
    rec.recognize_name(frame)              # -> "Abhinav" | None   (spec helper)

Faces are found on a downscaled frame (FRAME_SCALE, default 0.5), which is what
makes this fast enough on a Pi, then encoded from the full-resolution frame so the
fingerprint is built from real detail, not a 40-pixel thumbnail. Matching uses
face_recognition's distance with tolerance FACE_TOLERANCE (0.5; lower is stricter).

Encodings are stored as JSON (128 numbers per sample), not pickle, so the file is
readable and safe to load.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import warnings
from dataclasses import dataclass, field

import numpy as np

import config

log = logging.getLogger("faces")

# face_recognition_models imports the deprecated pkg_resources: harmless, hide it.
warnings.filterwarnings("ignore", message=".*pkg_resources.*")


def _fr():
    import face_recognition  # slow import (~1-3 s): load on first use

    return face_recognition


@dataclass
class Face:
    name: str | None          # None = unknown person
    distance: float           # to the best match (lower = more similar)
    box: tuple[int, int, int, int]  # top, right, bottom, left in full-frame pixels
    encoding: np.ndarray = field(repr=False)

    @property
    def area(self) -> int:
        top, right, bottom, left = self.box
        return max(0, bottom - top) * max(0, right - left)


class FaceStore:
    """Known people: {name: [encoding, ...]} persisted to JSON. Thread-safe."""

    def __init__(self, path=None):
        self.path = path or config.ENCODINGS_FILE
        self._lock = threading.RLock()
        self._people: dict[str, list[np.ndarray]] = {}
        self._mtime = 0.0
        self.reload()

    def reload(self) -> None:
        with self._lock:
            try:
                with open(self.path, encoding="utf-8") as f:
                    raw = json.load(f).get("people", {})
                self._people = {n: [np.asarray(e, dtype=np.float64) for e in encs]
                                for n, encs in raw.items() if encs}
                self._mtime = os.path.getmtime(self.path)
            except FileNotFoundError:
                self._people = {}
            except (OSError, ValueError):
                log.exception("could not read %s", self.path)

    def reload_if_changed(self) -> bool:
        """Pick up people enrolled by the enroll.py CLI while FaceKey runs."""
        try:
            changed = os.path.getmtime(self.path) != self._mtime
        except OSError:
            return False
        if changed:
            self.reload()
            log.info("face store reloaded: %s", ", ".join(self.names()) or "empty")
        return changed

    def _save(self) -> None:
        config.ensure_dirs()
        data = {"version": 1, "people": {n: [e.tolist() for e in encs] for n, encs in self._people.items()}}
        tmp = f"{self.path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)
        self._mtime = os.path.getmtime(self.path)

    def _key(self, name: str) -> str | None:
        return next((n for n in self._people if n.lower() == name.lower()), None)

    def add(self, name: str, encodings: list[np.ndarray]) -> int:
        with self._lock:
            key = self._key(name) or name.strip()
            self._people.setdefault(key, []).extend(np.asarray(e, dtype=np.float64) for e in encodings)
            self._save()
            return len(self._people[key])

    def remove(self, name: str) -> bool:
        with self._lock:
            key = self._key(name)
            if key is None:
                return False
            del self._people[key]
            self._save()
            return True

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._people)

    def count(self, name: str) -> int:
        with self._lock:
            key = self._key(name)
            return len(self._people.get(key, [])) if key else 0

    def flat(self) -> tuple[list[str], np.ndarray]:
        """(names, encodings) with one row per sample, for vectorised matching."""
        with self._lock:
            names = [n for n, encs in self._people.items() for _ in encs]
            encs = [e for es in self._people.values() for e in es]
        return names, (np.vstack(encs) if encs else np.empty((0, 128)))


class Recognizer:
    def __init__(self, store: FaceStore | None = None, tolerance: float | None = None):
        self.store = store or FaceStore()
        self.tolerance = config.FACE_TOLERANCE if tolerance is None else tolerance

    def detect(self, frame, scale: float | None = None, jitters: int = 1, upsample: int = 1):
        """-> [(box_full_frame, encoding)] for every face in a BGR frame.

        Faces are looked for at `scale` (upsample=1 also finds faces half the size,
        at ~4x the cost) and encoded from the full-resolution frame."""
        import cv2

        scale = config.FRAME_SCALE if scale is None else scale
        small = cv2.resize(frame, (0, 0), fx=scale, fy=scale,
                           interpolation=cv2.INTER_AREA) if scale != 1 else frame
        fr = _fr()
        locations = fr.face_locations(cv2.cvtColor(small, cv2.COLOR_BGR2RGB),
                                      number_of_times_to_upsample=upsample, model="hog")
        if not locations:
            return []
        h, w = frame.shape[:2]
        inv = 1 / scale
        boxes = [(max(0, int(t * inv)), min(w, int(r * inv)), min(h, int(b * inv)), max(0, int(l * inv)))
                 for t, r, b, l in locations]
        rgb_full = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        encodings = fr.face_encodings(rgb_full, boxes, num_jitters=jitters)
        return list(zip(boxes, encodings))

    def match(self, encoding: np.ndarray) -> tuple[str | None, float]:
        names, known = self.store.flat()
        if not names:
            return None, 1.0
        distances = _fr().face_distance(known, encoding)
        best: dict[str, float] = {}
        for n, d in zip(names, distances):
            best[n] = min(best.get(n, 9.0), float(d))
        name, dist = min(best.items(), key=lambda kv: kv[1])
        return (name if dist <= self.tolerance else None), dist

    def recognize(self, frame, scale: float | None = None) -> list[Face]:
        found = self.detect(frame, scale, upsample=config.DETECT_UPSAMPLE)
        retry = config.DETECT_RETRY_SCALE
        if not found and scale is None and retry > config.FRAME_SCALE:
            found = self.detect(frame, retry, upsample=0)  # a dim or smaller face
        faces = []
        for box, enc in found:
            name, dist = self.match(enc)
            faces.append(Face(name, dist, box, enc))
        return sorted(faces, key=lambda f: f.area, reverse=True)  # closest (biggest) first

    def landmarks(self, frame, box, scale: float = 0.5) -> dict | None:
        """68-point landmarks (eyes, nose, ...) for one known face box. Skips face
        detection, so it's fast enough for blink checking (~5 ms on a Mac)."""
        import cv2

        top, right, bottom, left = box
        small = cv2.resize(frame, (0, 0), fx=scale, fy=scale)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        loc = (int(top * scale), int(right * scale), int(bottom * scale), int(left * scale))
        found = _fr().face_landmarks(rgb, face_locations=[loc], model="large")
        return found[0] if found else None

    def recognize_name(self, frame) -> str | None:
        faces = self.recognize(frame)
        return faces[0].name if faces else None


def crop_face(frame, box, margin: float = 0.35):
    top, right, bottom, left = box
    h, w = frame.shape[:2]
    mh, mw = int((bottom - top) * margin), int((right - left) * margin)
    return frame[max(0, top - mh):min(h, bottom + mh), max(0, left - mw):min(w, right + mw)]
