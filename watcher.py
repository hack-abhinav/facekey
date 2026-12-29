"""
Sensor -> camera -> face recognition -> (liveness) -> door.

The camera stays OFF until the distance sensor sees someone closer than 50 cm.
Then it runs for CAMERA_ACTIVE_SECONDS (15 s; once more if they're still
standing there) and sleeps again.

    known resident, CONFIRM_FRAMES in a row  -> blink check -> unlock 10 s, log granted/face
    guest with a valid pass / inside schedule -> blink check -> unlock
    guest pass expired / outside schedule     -> on_visitor(): owner decides on Telegram
    face matches but never blinks (photo?)    -> on_visitor(): owner decides
    unknown face, UNKNOWN_FRAMES in a row     -> on_visitor(): photo + ✅/❌ to the owner
    pending "enroll <name>" from Telegram     -> capture ENROLL_SAMPLES of the face and save it
    request_photo() from Telegram             -> grab a frame now (no unlocking, no alerts)

Runs on its own thread; Telegram/Firestore calls it makes are queued on other
threads, so the camera loop never waits for the network.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field

import config
from camera import CameraError, make_camera, save_snapshot
from liveness import LivenessCheck
from recognizer import Face, Recognizer, crop_face

log = logging.getLogger("watcher")

DECISION_COOLDOWN_SECONDS = 15  # after a decision, ignore the sensor while they walk in


@dataclass
class PendingEnroll:
    name: str
    requested_by: str
    expires: float
    samples: list = field(default_factory=list)
    last_sample: float = 0.0
    best_frame: object = None
    best_box: tuple | None = None


def draw_faces(frame, faces=(), banner: str = ""):
    """Copy of the frame with green (known) / red (unknown) boxes and an optional banner."""
    import cv2

    img = frame.copy()
    for f in faces:
        top, right, bottom, left = f.box
        color = (80, 200, 80) if f.name else (60, 60, 230)  # BGR
        label = f.name if f.name else "UNKNOWN"
        if f.distance:
            label += f" {f.distance:.2f}"
        cv2.rectangle(img, (left, top), (right, bottom), color, 3)
        cv2.rectangle(img, (left, max(0, top - 30)), (right, top), color, -1)
        cv2.putText(img, label, (left + 6, max(20, top - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (255, 255, 255), 2)
    if banner:
        cv2.rectangle(img, (0, 0), (img.shape[1], 36), (40, 160, 230), -1)
        cv2.putText(img, banner, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
    return img


class FaceWatcher(threading.Thread):
    def __init__(self, hw, door, db, recognizer: Recognizer, camera_factory: Callable = make_camera,
                 notify=None, on_visitor: Callable | None = None,
                 liveness_factory: Callable | None = None, clock: Callable = time.monotonic):
        super().__init__(name="face-watcher", daemon=True)
        self.hw, self.door, self.db, self.recognizer = hw, door, db, recognizer
        self.camera_factory = camera_factory
        self.notify = notify            # TelegramBot (notify_owners_t) or None
        # fn(snapshot_path, frame, reason, name) -> owner approval flow (visitors.VisitorDesk)
        self.on_visitor = on_visitor
        self.liveness_factory = liveness_factory or (lambda: LivenessCheck(self.recognizer))
        self.clock = clock
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._lock = threading.Lock()
        self._session_end = 0.0
        self._decisions = False         # True when woken by the sensor (not just for a photo)
        self._photo_requests: list[Future] = []
        self.cooldown_until = 0.0
        self.pending_enroll: PendingEnroll | None = None
        self.sessions = 0
        # live view for the on-screen panel (only encoded while someone is watching it)
        self.camera_on = False
        self.status_text = "asleep"
        self._preview_until = 0.0
        self._preview_jpeg: bytes | None = None

    # --- called from other threads (sensor callback, Telegram, panel) ---------------------------

    def wake(self, distance_cm: float | None = None) -> bool:
        now = self.clock()
        if now < self.cooldown_until and self.pending_enroll is None:
            log.debug("wake ignored (cooldown)")
            return False
        with self._lock:
            self._session_end = max(self._session_end, now + config.CAMERA_ACTIVE_SECONDS)
            self._decisions = True
        self._wake.set()
        return True

    def request_photo(self, timeout: float = 12.0):
        """Grab one frame now, even if nobody triggered the sensor.
        -> (annotated_frame, faces) or None. Never unlocks or alerts by itself."""
        fut: Future = Future()
        with self._lock:
            self._photo_requests.append(fut)
            self._session_end = max(self._session_end, self.clock() + 5)
        self._wake.set()
        try:
            return fut.result(timeout)
        except Exception:  # noqa: BLE001 - timeout or camera failure
            with self._lock:
                if fut in self._photo_requests:
                    self._photo_requests.remove(fut)
            return None

    def request_enroll(self, name: str, requested_by: str, lang: str = "en") -> str:
        from messages import t

        minutes = config.ENROLL_TIMEOUT_MINUTES
        with self._lock:
            self.pending_enroll = PendingEnroll(name.strip(), requested_by,
                                                self.clock() + minutes * 60)
        log.info("enrolment of %s requested by %s (%g min)", name, requested_by, minutes)
        if self.hw.someone_present():  # already standing at the door
            self.wake()
        return t("enroll_started", lang, name=name, minutes=f"{minutes:g}")

    def want_preview(self) -> bytes | None:
        """Called by the panel: keep drawing preview frames for 3 more seconds."""
        self._preview_until = time.monotonic() + 3
        return self._preview_jpeg if self.camera_on else None

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self.is_alive():
            self.join(timeout=5)

    # --- main loop ------------------------------------------------------------------------------

    def run(self) -> None:
        try:  # load dlib/face_recognition now (~3 s) instead of on the first visitor
            from recognizer import _fr

            _fr()
        except Exception:
            log.exception("face_recognition failed to load")
        log.info("face watcher ready: camera sleeps until someone is within %g cm (liveness: %s)",
                 config.DISTANCE_THRESHOLD_CM, config.LIVENESS)
        while not self._stopping.is_set():
            self._wake.wait(timeout=1.0)
            self._expire_enroll()
            if self._stopping.is_set():
                break
            if not self._wake.is_set():
                continue
            self._wake.clear()
            try:
                self._session()
            except Exception:
                log.exception("camera session crashed — will retry on the next wake-up")
            finally:
                self._fail_photo_requests()

    def _session(self) -> None:
        self.sessions += 1
        self.recognizer.store.reload_if_changed()
        cam = self.camera_factory()
        try:
            cam.open()
        except CameraError as e:
            log.error("camera: %s", e)
            return
        log.info("camera awake for %gs", config.CAMERA_ACTIVE_SECONDS)
        self.camera_on, self.status_text = True, "looking for a face…"
        period = 1.0 / max(config.MAX_FPS, 0.5)
        known_name, known_streak, unknown_streak = None, 0, 0
        extended = False
        try:
            while not self._stopping.is_set():
                start = self.clock()
                with self._lock:
                    end, decisions = self._session_end, self._decisions
                if start >= end:
                    if decisions and not extended and self.hw.someone_present():
                        extended = True  # still standing there: one more round
                        with self._lock:
                            self._session_end = start + config.CAMERA_ACTIVE_SECONDS
                        continue
                    break

                frame = cam.read()
                if frame is None:
                    self._stopping.wait(0.1)
                    continue

                if self._photo_requests:
                    faces = self.recognizer.recognize(frame)
                    self._fulfil_photos(frame, faces)
                    if not decisions and self._active_enroll() is None:
                        break  # photo-only session: done

                pending = self._active_enroll()
                if pending is not None:
                    self.status_text = (f"enrolling {pending.name}: "
                                        f"{len(pending.samples)}/{config.ENROLL_SAMPLES}")
                    self._preview(frame, banner=self.status_text)
                    if self._enroll_step(pending, frame):
                        break
                    self._stopping.wait(max(0.0, period - (self.clock() - start)))
                    continue

                if not decisions:
                    self._stopping.wait(0.05)
                    continue

                faces = self.recognizer.recognize(frame)
                self._preview(frame, faces)
                if not faces:
                    known_name, known_streak, unknown_streak = None, 0, 0
                elif faces[0].name:  # closest face is someone we know
                    name = faces[0].name
                    known_streak = known_streak + 1 if name == known_name else 1
                    known_name, unknown_streak = name, 0
                    if known_streak >= config.CONFIRM_FRAMES:
                        self._known(name, frame, faces[0], cam)
                        break
                else:
                    known_name, known_streak = None, 0
                    unknown_streak += 1
                    if unknown_streak >= config.UNKNOWN_FRAMES:
                        self._unknown(frame)
                        break
                self._stopping.wait(max(0.0, period - (self.clock() - start)))
        finally:
            cam.close()
            with self._lock:
                self._decisions = False
            self.camera_on, self.status_text = False, "asleep"
            log.info("camera asleep")

    # --- decisions ----------------------------------------------------------------------------

    def _visitor(self, snap, frame, reason: str, name: str | None) -> None:
        """Hand over to the owner-approval flow (or the simple fallback without it)."""
        if self.on_visitor is not None:
            self.on_visitor(snap, frame, reason, name)
            return
        if reason == "unknown":
            self.db.log_access("unknown", "unrecognized", "face", snap.name)
            self._notify("unknown_visitor", snap, time=time.strftime("%H:%M"))
        else:
            self.hw.beep_deny()
            self.db.log_access(name or "unknown", "denied", "face", snap.name, reason=reason)
            if reason == "guest_expired":
                self._notify("guest_expired_denied", snap, name=name)

    def _known(self, name: str, frame, face: Face, cam) -> None:
        access = self.db.access_for(name)
        self.cooldown_until = self.clock() + DECISION_COOLDOWN_SECONDS
        if access in ("expired", "outside_hours"):
            snap = save_snapshot(frame, name)
            reason = "guest_expired" if access == "expired" else "outside_hours"
            log.warning("%s recognised but not allowed now (%s) — asking the owner", name, reason)
            self.status_text = f"{name}: not allowed now -> owner asked"
            self._visitor(snap, frame, reason, name)
            return

        live, frame = self._liveness(cam, name, face.box, frame)
        snap = save_snapshot(frame, name)
        self.cooldown_until = self.clock() + DECISION_COOLDOWN_SECONDS
        if not live:
            log.warning("%s matched but failed the liveness check — possible photo", name)
            self.status_text = f"{name}: no blink -> owner asked"
            self._visitor(snap, frame, "no_liveness", name)
            return

        method = "guest" if access == "guest" else "face"
        self.status_text = f"recognised {name} -> door unlocked"
        log.info("recognised %s (distance %.2f) -> unlocking", name, face.distance)
        self.door.unlock(method=method, who=name)
        self.db.log_access(name, "granted", method, snap.name,
                           **({"reason": "scheduled"} if access == "scheduled" else {}))
        if config.NOTIFY_KNOWN_FACES:
            self._notify("guest_entered" if method == "guest" else "known_entered", None, name=name)

    def _liveness(self, cam, name: str, box, frame):
        """Watch the face for a blink / head turn. -> (passed, last_frame)"""
        check = self.liveness_factory()
        if not check.enabled:
            return True, frame
        banner = f"{name}: {check.prompt}"
        self.status_text = banner
        log.info("%s recognised — liveness check (%s)", name, config.LIVENESS)
        end = self.clock() + config.LIVENESS_SECONDS
        frames = 0
        while self.clock() < end and not self._stopping.is_set():
            f = cam.read()
            if f is None:
                self._stopping.wait(0.02)
                continue
            frame, frames = f, frames + 1
            if frames % 10 == 0:  # they may have moved: refresh the face box
                found = self.recognizer.detect(frame, upsample=config.DETECT_UPSAMPLE)
                if found:
                    box = max(found, key=lambda x: (x[0][2] - x[0][0]) * (x[0][1] - x[0][3]))[0]
            self._preview(frame, [Face(name, 0.0, box, None)], banner=banner)
            if check.feed(frame, box):
                log.info("liveness passed after %d frames", frames)
                return True, frame
        log.info("liveness not passed: %d frames in %gs", frames, config.LIVENESS_SECONDS)
        return False, frame

    def _unknown(self, frame) -> None:
        snap = save_snapshot(frame, "unknown")
        self.cooldown_until = self.clock() + DECISION_COOLDOWN_SECONDS
        log.warning("unknown visitor — snapshot %s", snap.name)
        self.status_text = "unknown visitor -> owner asked"
        self._visitor(snap, frame, "unknown", None)

    # --- photos on request -------------------------------------------------------------------------

    def _fulfil_photos(self, frame, faces) -> None:
        img = draw_faces(frame, faces)
        with self._lock:
            waiting, self._photo_requests = self._photo_requests, []
        for fut in waiting:
            if not fut.done():
                fut.set_result((img, faces))

    def _fail_photo_requests(self) -> None:
        with self._lock:
            waiting, self._photo_requests = self._photo_requests, []
        for fut in waiting:
            if not fut.done():
                fut.set_exception(CameraError("no frame from the camera"))

    # --- live preview for the panel --------------------------------------------------------------

    def _preview(self, frame, faces=(), banner: str = "") -> None:
        if time.monotonic() > self._preview_until:
            return
        import cv2

        ok, buf = cv2.imencode(".jpg", draw_faces(frame, faces, banner), [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            self._preview_jpeg = buf.tobytes()

    # --- enrolment -------------------------------------------------------------------------------

    def _active_enroll(self) -> PendingEnroll | None:
        with self._lock:
            p = self.pending_enroll
        return p if p is not None and self.clock() < p.expires else None

    def _expire_enroll(self) -> None:
        with self._lock:
            p = self.pending_enroll
            if p is None or self.clock() < p.expires:
                return
            self.pending_enroll = None
        log.info("enrolment of %s expired", p.name)
        self._notify("enroll_expired", None, name=p.name)

    def _enroll_step(self, p: PendingEnroll, frame) -> bool:
        """Collect one sample if exactly one face is visible. True when finished."""
        found = self.recognizer.detect(frame, scale=config.ENROLL_SCALE)
        if len(found) != 1:
            return False  # nobody, or several people: wait for one clear face
        box, enc = found[0]
        other, _ = self.recognizer.match(enc)
        if other and other.lower() != p.name.lower():
            with self._lock:
                self.pending_enroll = None
            log.warning("enrolment of %s refused: that face is already %s", p.name, other)
            self._notify("enroll_duplicate", None, name=p.name, other=other)
            return True
        now = self.clock()
        if p.samples and now - p.last_sample < 0.3:
            return False  # space samples out a little for variety
        p.samples.append(enc)
        p.last_sample = now
        top, right, bottom, left = box
        if p.best_box is None or (bottom - top) * (right - left) > (
                (p.best_box[2] - p.best_box[0]) * (p.best_box[1] - p.best_box[3])):
            p.best_frame, p.best_box = frame.copy(), box
        log.info("enrolling %s: sample %d/%d", p.name, len(p.samples), config.ENROLL_SAMPLES)
        if len(p.samples) < config.ENROLL_SAMPLES:
            return False

        role = ("guest" if self.db.get_guest(p.name)
                else "scheduled" if self.db.get_schedule(p.name) else "resident")
        photo = save_person(self.recognizer.store, self.db, p.name, p.samples, p.best_frame,
                            p.best_box, role=role, added_by=p.requested_by)
        with self._lock:
            self.pending_enroll = None
        self.cooldown_until = self.clock() + DECISION_COOLDOWN_SECONDS
        self._notify(f"enroll_done_{role}", photo, name=p.name, n=len(p.samples))
        return True

    def _notify(self, key: str, image=None, **kw) -> None:
        if self.notify is not None:
            self.notify.notify_owners_t(key, image_path=image, **kw)


def save_person(store, db, name: str, encodings: list, frame=None, box=None,
                role: str = "resident", added_by: str = "cli"):
    """Store encodings, a face photo (data/faces/<name>/) and the users record. -> photo path"""
    import cv2

    total = store.add(name, encodings)
    db.add_user(name, role=role, samples=total, added_by=added_by)
    photo = None
    if frame is not None and box is not None:
        folder = config.FACES_DIR / name.lower().replace(" ", "_")
        folder.mkdir(parents=True, exist_ok=True)
        photo = folder / f"{time.strftime('%Y%m%d-%H%M%S')}.jpg"
        cv2.imwrite(str(photo), crop_face(frame, box))
    log.info("enrolled %s as %s (%d samples total)", name, role, total)
    return photo
