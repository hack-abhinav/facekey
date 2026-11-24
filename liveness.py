"""
Liveness check: is this a real person, or a photo / phone screen held up to the camera?

    LIVENESS=blink  -> wait for one blink. Eye aspect ratio (EAR) from the 68-point
                       face landmarks: open eyes ~0.3, shut eyes < 0.2. Needs ~8+ fps
                       (Mac, Pi 4/5).
    LIVENESS=turn   -> wait for a small head turn (the nose moves sideways relative to
                       the eyes). Works at low frame rates (Pi Zero 2 W).
    LIVENESS=off    -> no check.

A printed photo or a still phone picture never blinks or turns, so the door
stays shut and the owner gets the photo to decide. (A *video* of the person
could still pass; that limitation belongs in the report.)
"""

from __future__ import annotations

import math

import config


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def eye_aspect_ratio(eye: list[tuple[float, float]]) -> float:
    """6 points p1..p6 around one eye -> (|p2-p6| + |p3-p5|) / (2 |p1-p4|)."""
    p1, p2, p3, p4, p5, p6 = eye
    width = _dist(p1, p4)
    return 0.0 if width == 0 else (_dist(p2, p6) + _dist(p3, p5)) / (2.0 * width)


def mean_ear(landmarks: dict) -> float | None:
    left, right = landmarks.get("left_eye"), landmarks.get("right_eye")
    if not left or not right or len(left) != 6 or len(right) != 6:
        return None
    return (eye_aspect_ratio(left) + eye_aspect_ratio(right)) / 2


def yaw_ratio(landmarks: dict) -> float | None:
    """Nose position between the eyes: about 0 looking straight, +/- when turning."""
    left, right, nose = landmarks.get("left_eye"), landmarks.get("right_eye"), landmarks.get("nose_tip")
    if not left or not right or not nose:
        return None
    lx = sum(p[0] for p in left) / len(left)
    rx = sum(p[0] for p in right) / len(right)
    nx = sum(p[0] for p in nose) / len(nose)
    span = abs(rx - lx)
    return None if span == 0 else (nx - (lx + rx) / 2) / span


class BlinkDetector:
    """Passes after: eyes seen open -> eyes shut -> eyes open again."""

    def __init__(self, closed: float | None = None, opened: float | None = None):
        self.closed = config.BLINK_EAR_CLOSED if closed is None else closed
        self.opened = config.BLINK_EAR_OPEN if opened is None else opened
        self.seen_open = self.seen_closed = False

    def update(self, ear: float | None) -> bool:
        if ear is None:
            return False
        if ear >= self.opened:
            if self.seen_closed:
                return True
            self.seen_open = True
        elif ear <= self.closed and self.seen_open:
            self.seen_closed = True
        return False


class TurnDetector:
    """Passes once the head has turned by `needed` (nose shift / eye distance)."""

    def __init__(self, needed: float = 0.18):
        self.needed = needed
        self.lo = self.hi = None

    def update(self, yaw: float | None) -> bool:
        if yaw is None:
            return False
        self.lo = yaw if self.lo is None else min(self.lo, yaw)
        self.hi = yaw if self.hi is None else max(self.hi, yaw)
        return (self.hi - self.lo) >= self.needed


class LivenessCheck:
    """Feed it frames of the person; it says when they've proven they're live."""

    def __init__(self, recognizer, mode: str | None = None):
        self.recognizer = recognizer
        self.mode = (mode or config.LIVENESS).lower()
        self.detector = TurnDetector() if self.mode == "turn" else BlinkDetector()
        self.frames = 0

    @property
    def enabled(self) -> bool:
        return self.mode in ("blink", "turn")

    @property
    def prompt(self) -> str:
        return "please turn your head slightly" if self.mode == "turn" else "please blink"

    def feed(self, frame, box) -> bool:
        self.frames += 1
        lm = self.recognizer.landmarks(frame, box)
        if lm is None:
            return False
        if self.mode == "turn":
            return self.detector.update(yaw_ratio(lm))
        return self.detector.update(mean_ear(lm))
