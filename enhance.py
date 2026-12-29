"""
Picture clean-up, in two strengths (CAMERA_ENHANCE=on, the default):

    from enhance import lift, for_people
    frame = lift(frame)         # every camera frame: what recognition sees
    photo = for_people(frame)   # snapshots / Telegram photos: what people see

lift() only brightens a face that is too dark: a doorway at night, or a person
standing in front of a bright window. Brightness is measured in the middle of the
picture, where the face is, so a bright background doesn't hide a dark face. A
well-lit frame passes through unchanged. Only the brightness (L) channel changes,
so skin colour doesn't shift.

for_people() adds local contrast (CLAHE) and light sharpening on top. That looks
better to a person but makes dlib's face fingerprint worse, so recognition never
gets it. Measured on the enrolled faces (synthetic distance/lighting sweep):

                      faces found          own-vs-other gap (bigger = safer)
                    raw   lift  people      raw    lift   people
    normal light    40    40    40         0.59   0.59   0.47
    dark            17    29    29         0.39   0.44   0.40
    backlit         22    32    26         0.46   0.47   0.39

Cost: under 1 ms (lift) and a few ms (for_people) for 640x480 on a Mac; a few
times that on a Pi 4.
"""

from __future__ import annotations

import numpy as np

import config

TARGET_BRIGHTNESS = 115.0  # mean L (0-255) of the face area we lift towards
_clahe = None
_luts: dict[float, np.ndarray] = {}


def _get_clahe():
    global _clahe
    if _clahe is None:
        import cv2

        _clahe = cv2.createCLAHE(clipLimit=config.ENHANCE_CONTRAST, tileGridSize=(8, 8))
    return _clahe


def _gamma_lut(gamma: float) -> np.ndarray:
    gamma = round(gamma, 2)  # a handful of cached tables is plenty
    lut = _luts.get(gamma)
    if lut is None:
        lut = np.clip(((np.arange(256) / 255.0) ** gamma) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        _luts[gamma] = lut
    return lut


def lift_gamma(mean_l: float, target: float = TARGET_BRIGHTNESS) -> float:
    """Gamma (< 1 brightens) that moves a mean brightness of mean_l towards target.
    1.0 (no change) for an area that is already bright enough."""
    if mean_l >= target or mean_l <= 1:
        return 1.0
    g = np.log(target / 255.0) / np.log(mean_l / 255.0)
    return float(max(0.45, min(1.0, g)))  # cap: a near-black frame only gets noisier


def _centre_mean(l_chan) -> float:
    h, w = l_chan.shape
    return float(l_chan[h // 4:3 * h // 4:2, w // 4:3 * w // 4:2].mean())


def _ok(frame) -> bool:
    return frame is not None and frame.ndim == 3 and frame.dtype == np.uint8


def _lift_l(l_chan):
    gamma = lift_gamma(_centre_mean(l_chan))
    if gamma < 1.0:
        import cv2

        l_chan = cv2.LUT(l_chan, _gamma_lut(gamma))
    return l_chan


def lift(frame):
    """Brighten a too-dark face area; anything else is returned as it is."""
    if not _ok(frame):
        return frame
    import cv2

    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l_chan = lab[..., 0]
    if lift_gamma(_centre_mean(l_chan)) >= 1.0:
        return frame  # well lit: skip the colour round trip entirely
    lab[..., 0] = _lift_l(l_chan)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def for_people(frame):
    """lift() + local contrast + light sharpening, for photos a person looks at."""
    if not _ok(frame):
        return frame
    import cv2

    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l_chan = _lift_l(lab[..., 0])
    if config.ENHANCE_CONTRAST > 0:
        l_chan = _get_clahe().apply(l_chan)
    amount = config.ENHANCE_SHARPEN
    if amount > 0:
        blur = cv2.GaussianBlur(l_chan, (0, 0), 1.2)
        l_chan = cv2.addWeighted(l_chan, 1 + amount, blur, -amount, 0)
    lab[..., 0] = l_chan
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
