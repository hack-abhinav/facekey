"""
Camera interface with two implementations and the same methods:

    WebcamCamera  - laptop webcam through OpenCV (Mac)
    PiCamera      - any libcamera Pi camera through picamera2 (Pi): v1.3 (OV5647),
                    V2 (IMX219), Module 3 (IMX708)

    cam = make_camera()          # picks one from config.CAMERA
    cam.open()
    frame = cam.read()           # BGR numpy array (OpenCV order) or None
    cam.close()
    # or: with make_camera() as cam: ...

Every frame from read() is rotated (CAMERA_ROTATE) and, if the face area is too
dark, brightened by enhance.lift (CAMERA_ENHANCE); cam.last_raw keeps the untouched
frame for before/after checks. Snapshots get the fuller enhance.for_people.

Also: save_snapshot(frame) and cleanup_snapshots() for the 24 h snapshot store.
"""

from __future__ import annotations

import logging
import secrets
import sys
import time
from pathlib import Path

import config

log = logging.getLogger("camera")

WIDTH, HEIGHT = config.CAMERA_WIDTH, config.CAMERA_HEIGHT


class CameraError(RuntimeError):
    pass


class Camera:
    name = "camera"

    def __init__(self):
        self._open = False
        self.last_raw = None  # last frame before enhancement

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> None:
        raise NotImplementedError

    def _grab(self):
        """One raw frame straight from the device, or None."""
        raise NotImplementedError

    def read(self):
        if not self._open:
            return None
        frame = self._rotate(self._grab())
        self.last_raw = frame
        if frame is None or not config.CAMERA_ENHANCE:
            return frame
        from enhance import lift

        return lift(frame)

    def close(self) -> None:
        raise NotImplementedError

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()

    @staticmethod
    def _rotate(frame):
        if frame is None or not config.CAMERA_ROTATE:
            return frame
        import cv2

        codes = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
        return cv2.rotate(frame, codes[config.CAMERA_ROTATE])


class WebcamCamera(Camera):
    name = "webcam"

    def __init__(self, index: int | None = None):
        super().__init__()
        self.index = config.WEBCAM_INDEX if index is None else index
        self.cap = None

    def open(self) -> None:
        if self._open:
            return
        import cv2

        backend = cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(self.index, backend)
        if not self.cap.isOpened():
            self.cap.release()
            hint = (" On macOS allow camera access: System Settings > Privacy & Security > "
                    "Camera > turn on the app you run FaceKey from (Terminal / Claude), "
                    "then restart it." if sys.platform == "darwin" else "")
            raise CameraError(f"could not open webcam {self.index}.{hint}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        for _ in range(5):  # first frames are often black while exposure settles
            self.cap.read()
        self._open = True
        log.info("webcam %d on", self.index)

    def _grab(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self._open:
            log.info("webcam off")
        self._open = False


class PiCamera(Camera):
    name = "picamera"

    def __init__(self):
        super().__init__()
        self.cam = None
        self.model = "unknown"   # sensor name, e.g. "ov5647" (v1.3), "imx219" (V2), "imx708" (Module 3)
        self.autofocus = False

    def open(self) -> None:
        if self._open:
            return
        try:
            from picamera2 import Picamera2
        except ImportError as e:
            raise CameraError("picamera2 not installed: sudo apt install python3-picamera2 "
                              "(and create the venv with --system-site-packages)") from e
        try:
            self.cam = Picamera2()
            # picamera2's "RGB888" is stored as B,G,R: exactly what OpenCV expects.
            cfg = self.cam.create_video_configuration(main={"size": (WIDTH, HEIGHT), "format": "RGB888"})
            self.cam.configure(cfg)
            self.cam.start()
        except Exception as e:
            self.close()
            raise CameraError(f"Pi camera failed to start: {e} (cable seated? `rpicam-hello` works?)") from e
        self.model = str(self.cam.camera_properties.get("Model", "unknown"))
        self._tune()
        time.sleep(0.5)  # let auto-exposure settle
        self._open = True
        log.info("Pi camera on (%s, %s)", self.model,
                 "autofocus" if self.autofocus
                 else f"focus locked at {config.CAMERA_FOCUS_CM:g} cm" if config.CAMERA_FOCUS_CM > 0
                 and "LensPosition" in self.cam.camera_controls else "fixed focus")

    def _tune(self) -> None:
        """Picture-quality settings, only those this sensor advertises:

        NoiseReductionMode HighQuality  less grain than the video default (Fast)
        Sharpness CAMERA_SHARPNESS      only if changed: extra sharpening hurt matching
        ExposureValue CAMERA_EV         brighter picture for a backlit doorway
        FrameDurationLimits             lets auto-exposure go up to CAMERA_MAX_EXPOSURE_MS
                                        in the dark (video mode stops at 33 ms)
        AfMode Continuous               Module 3 only; v1.3 and V2 are fixed focus
                                        (fine for faces at 40-60 cm)
        LensPosition                    Module 3 with CAMERA_FOCUS_CM: focus locked at
                                        that distance instead (works in the dark)
        """
        have = self.cam.camera_controls
        wanted = {}
        if "NoiseReductionMode" in have:
            wanted["NoiseReductionMode"] = _enum("draft.NoiseReductionModeEnum.HighQuality", 2)
        if "Sharpness" in have and config.CAMERA_SHARPNESS != 1.0:
            wanted["Sharpness"] = config.CAMERA_SHARPNESS
        if "ExposureValue" in have and config.CAMERA_EV:
            wanted["ExposureValue"] = config.CAMERA_EV
        if "FrameDurationLimits" in have and config.CAMERA_MAX_EXPOSURE_MS > 33.4:
            # min stays 33 ms: in good light it still runs at 30 fps with short exposures
            wanted["FrameDurationLimits"] = (33333, int(config.CAMERA_MAX_EXPOSURE_MS * 1000))
        if "AfMode" in have and config.CAMERA_FOCUS_CM > 0 and "LensPosition" in have:
            wanted["AfMode"] = _enum("AfModeEnum.Manual", 0)
            wanted["LensPosition"] = 100.0 / config.CAMERA_FOCUS_CM  # dioptres
        elif "AfMode" in have:
            wanted["AfMode"] = _enum("AfModeEnum.Continuous", 2)
        if not wanted:
            return
        try:
            self.cam.set_controls(wanted)
            applied = list(wanted)
        except Exception:  # noqa: BLE001 - one bad control must not lose the others
            applied = []
            for key, value in wanted.items():
                try:
                    self.cam.set_controls({key: value})
                    applied.append(key)
                except Exception as e:  # noqa: BLE001
                    log.warning("camera control %s not set: %s", key, e)
        self.autofocus = "AfMode" in applied and "LensPosition" not in applied
        log.info("camera tuned: %s", ", ".join(applied) or "nothing")

    def _grab(self):
        return self.cam.capture_array("main")

    def close(self) -> None:
        if self.cam is not None:
            try:
                self.cam.stop()
                self.cam.close()
            except Exception:  # noqa: BLE001
                pass
            self.cam = None
        if self._open:
            log.info("Pi camera off")
        self._open = False


class FakeCamera(Camera):
    """For tests: returns the given frames in order (then the last one forever)."""

    name = "fake"

    def __init__(self, frames):
        super().__init__()
        self.frames = list(frames)
        self.opened = 0

    def open(self) -> None:
        self._open = True
        self.opened += 1

    def read(self):
        if not self._open or not self.frames:
            return None
        return self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]

    def close(self) -> None:
        self._open = False


def _enum(path: str, fallback: int):
    """A libcamera enum value such as "AfModeEnum.Continuous", or its integer if this
    libcamera build doesn't expose it (picamera2 accepts either)."""
    try:
        from libcamera import controls

        value = controls
        for part in path.split("."):
            value = getattr(value, part)
        return value
    except Exception:  # noqa: BLE001
        return fallback


def make_camera() -> Camera:
    return PiCamera() if config.CAMERA == "picamera" else WebcamCamera()


# --- snapshots ---------------------------------------------------------------------------

def save_snapshot(frame, label: str = "visitor") -> Path:
    import cv2

    config.ensure_dirs()
    if config.CAMERA_ENHANCE:
        from enhance import for_people

        frame = for_people(frame)
    safe = "".join(c for c in label.lower() if c.isalnum() or c in "-_")[:20] or "visitor"
    path = config.SNAPSHOT_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{safe}-{secrets.token_hex(2)}.jpg"
    cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return path


def cleanup_snapshots(max_age_hours: float | None = None) -> int:
    hours = config.SNAPSHOT_RETENTION_HOURS if max_age_hours is None else max_age_hours
    cutoff = time.time() - hours * 3600
    removed = 0
    for f in config.SNAPSHOT_DIR.glob("*.jpg"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
        except OSError:
            pass
    if removed:
        log.info("deleted %d snapshot(s) older than %gh", removed, hours)
    return removed
