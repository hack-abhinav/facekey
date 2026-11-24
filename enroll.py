"""
Add, remove and list known faces, or test recognition live.

    python enroll.py add Abhinav                  # from the camera: look at it for ~5 s
    python enroll.py add Ravi --guest             # guest: only enters with a valid guest pass
    python enroll.py add Priya --images a.jpg b.jpg c.jpg
    python enroll.py list
    python enroll.py remove Ravi
    python enroll.py test                         # prints who the camera sees, for 20 s

Easier alternative: send "enroll <name>" to the Telegram bot and have the person
stand at the door. A running FaceKey (main.py) picks up changes made here
automatically. On the Pi, only one program can use the camera at a time, so
stop FaceKey first (sudo systemctl stop facekey) or use the Telegram way.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

import config
from camera import CameraError, make_camera
from recognizer import FaceStore, Recognizer
from watcher import save_person

log = logging.getLogger("enroll")


def encodings_from_images(rec: Recognizer, paths: list[str]):
    import cv2

    encodings, best = [], (None, None)
    for p in paths:
        frame = cv2.imread(p)
        if frame is None:
            print(f"  ✗ {p}: can't read the image")
            continue
        found = rec.detect(frame, scale=1.0 if max(frame.shape[:2]) <= 1000 else 0.5, jitters=3)
        if len(found) != 1:
            print(f"  ✗ {p}: {len(found)} faces found (need exactly 1)")
            continue
        box, enc = found[0]
        encodings.append(enc)
        best = (frame, box)
        print(f"  ✓ {p}")
    return encodings, best[0], best[1]


def capture_from_camera(rec: Recognizer, samples: int, timeout: float = 40):
    encodings, best = [], (None, None)
    print(f"Look at the camera. Capturing {samples} samples — move your head slightly between them.")
    with make_camera() as cam:
        end = time.monotonic() + timeout
        last = 0.0
        while len(encodings) < samples and time.monotonic() < end:
            frame = cam.read()
            if frame is None:
                continue
            found = rec.detect(frame, scale=config.ENROLL_SCALE)
            if len(found) != 1:
                if time.monotonic() - last > 3:
                    print("  …" + (" no face yet" if not found else f" {len(found)} faces: only one person please"))
                    last = time.monotonic()
                continue
            box, enc = found[0]
            if encodings and time.monotonic() - last < 0.4:
                continue
            encodings.append(enc)
            best = (frame.copy(), box)
            last = time.monotonic()
            print(f"  ✓ sample {len(encodings)}/{samples}")
    return encodings, best[0], best[1]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Manage FaceKey's known faces")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="enroll a person")
    a.add_argument("name")
    a.add_argument("--images", nargs="+", help="photo files instead of the camera")
    a.add_argument("--guest", action="store_true", help="only enters while a guest pass is valid")
    a.add_argument("--samples", type=int, default=max(config.ENROLL_SAMPLES, 8))
    a.add_argument("--force", action="store_true", help="enroll even if the face matches someone else")
    r = sub.add_parser("remove", help="forget a person")
    r.add_argument("name")
    sub.add_parser("list", help="show enrolled people")
    tst = sub.add_parser("test", help="live recognition test")
    tst.add_argument("--seconds", type=float, default=20)
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    from db import get_db

    store = FaceStore()
    rec = Recognizer(store)

    if args.cmd == "list":
        db = get_db()
        names = store.names()
        if not names:
            print("Nobody enrolled yet. Try: python enroll.py add <your name>")
        for n in names:
            role = (db.get_user(n) or {}).get("role", "resident")
            extra = f", pass {'valid' if db.guest_is_valid(n) else 'NOT valid'}" if role == "guest" else ""
            print(f"  {n:20} {store.count(n):2} samples  ({role}{extra})")
        db.close()
        return 0

    if args.cmd == "remove":
        db = get_db()
        ok = store.remove(args.name)
        db.remove_user(args.name)
        db.close()
        print(f"Removed {args.name}." if ok else f"No one called {args.name}.")
        return 0 if ok else 1

    if args.cmd == "test":
        names = store.names()
        print(f"Known: {', '.join(names) or 'nobody'} | tolerance {rec.tolerance}. Ctrl+C to stop.")
        try:
            with make_camera() as cam:
                end = time.monotonic() + args.seconds
                while time.monotonic() < end:
                    frame = cam.read()
                    if frame is None:
                        continue
                    faces = rec.recognize(frame)
                    if faces:
                        print("  " + " | ".join(f"{f.name or 'UNKNOWN'} ({f.distance:.2f})" for f in faces))
                    time.sleep(0.3)
        except CameraError as e:
            print(f"Camera error: {e}")
            return 1
        except KeyboardInterrupt:
            pass
        return 0

    # add
    try:
        if args.images:
            encodings, frame, box = encodings_from_images(rec, args.images)
        else:
            encodings, frame, box = capture_from_camera(rec, args.samples)
    except CameraError as e:
        print(f"Camera error: {e}")
        return 1
    if not encodings:
        print("No usable face samples — nothing saved.")
        return 1
    if not args.force:
        others = {rec.match(e)[0] for e in encodings} - {None}
        others = {o for o in others if o.lower() != args.name.lower()}
        if others:
            print(f"This face already matches {', '.join(others)}. Use --force if you're sure.")
            return 1
    db = get_db()
    photo = save_person(store, db, args.name, encodings, frame, box,
                        role="guest" if args.guest else "resident", added_by="enroll.py")
    db.close()
    print(f"✅ Enrolled {args.name} with {len(encodings)} samples"
          f"{' as a GUEST (needs a valid guest pass)' if args.guest else ''}."
          f"{f' Photo: {photo}' if photo else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
