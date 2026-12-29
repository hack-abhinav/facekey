"""
Hardware self-test: run this once after wiring, before starting FaceKey.

    .venv/bin/python hwtest.py          # step by step, asks you to look/listen
    .venv/bin/python hwtest.py --auto   # no questions (also works on the Mac with mock pins)

Checks, in order: red LED, green LED, buzzer, relay + solenoid, distance sensor,
exit button, camera (+ face detection). Stop FaceKey first on the Pi
(sudo systemctl stop facekey): only one program can use the pins and camera.
"""

from __future__ import annotations

import argparse
import sys
import time

import config


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="FaceKey hardware self-test")
    ap.add_argument("--auto", action="store_true", help="don't ask questions")
    args = ap.parse_args(argv)
    results: list[tuple[str, str]] = []

    def ask(question: str) -> str:
        if args.auto:
            return "skipped (auto)"
        answer = input(f"    {question} [y/n] ").strip().lower()
        return "PASS" if answer.startswith("y") else "FAIL"

    print(f"FaceKey hardware test — {'MOCK pins' if config.MOCK_HARDWARE else 'REAL pins'}, "
          f"camera: {config.CAMERA}\n")
    from hardware import Hardware

    hw = Hardware()
    try:
        print(f"1. Red LED (GPIO{config.PIN_RED_LED}) on for 2 s")
        hw.red.on(); time.sleep(2); hw.red.off()
        results.append(("red LED", ask("Did the RED LED light up?")))

        print(f"2. Green LED (GPIO{config.PIN_GREEN_LED}) on for 2 s")
        hw.green.on(); time.sleep(2); hw.green.off()
        results.append(("green LED", ask("Did the GREEN LED light up?")))

        print(f"3. Buzzer (GPIO{config.PIN_BUZZER}): three beeps")
        hw.beep_deny(); time.sleep(1.2)
        results.append(("buzzer", ask("Did you hear three beeps (and silence after)?")))

        print(f"4. Relay (GPIO{config.PIN_RELAY}, {'active-low' if config.RELAY_ACTIVE_LOW else 'active-high'})"
              ": ON for 2 s, then OFF")
        hw.relay.on(); time.sleep(2); hw.relay.off(); time.sleep(0.5)
        results.append(("relay + solenoid", ask(
            "Did the relay click on, the solenoid pull in, and both RELEASE after 2 s? "
            "(Stuck on -> flip RELAY_ACTIVE_LOW / the relay's H-L jumper)")))

        print("5. Distance sensor: wave your hand 10-40 cm in front of it for 6 s")
        if hw.mock:
            hw.simulate_distance(25)
        readings = []
        end = time.monotonic() + 6
        while time.monotonic() < end:
            readings.append(hw.distance_cm())
            print(f"    {readings[-1]:6.1f} cm", end="\r")
            time.sleep(0.3)
        lo, hi = min(readings), max(readings)
        print(f"    min {lo:.0f} cm, max {hi:.0f} cm        ")
        results.append(("distance sensor", "PASS" if lo < config.DISTANCE_THRESHOLD_CM else
                        "FAIL (never closer than the threshold: check TRIG/ECHO wiring and 3.3 V)"))

        print(f"6. Exit button (GPIO{config.PIN_EXIT_BUTTON}): press it within 10 s")
        if hw.mock:
            hw.simulate_button_press()
            pressed = True
        else:
            pressed = hw.button.wait_for_press(timeout=10)
        results.append(("exit button", "PASS" if pressed else "FAIL (no press seen: button to GND?)"))

        print("7. Camera: taking a photo -> data/hwtest.jpg")
        results.append(("camera", camera_test()))
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        hw.relay.off()
        hw.close()

    print("\nResults")
    for name, res in results:
        mark = "✓" if res.startswith("PASS") else ("·" if res.startswith("skipped") else "✗")
        print(f"  {mark} {name:18} {res}")
    return 0 if all(not r.startswith("FAIL") for _, r in results) else 1


def camera_test() -> str:
    import cv2

    from camera import CameraError, make_camera
    from recognizer import FaceStore, Recognizer

    try:
        with make_camera() as cam:
            frame = raw = None
            for _ in range(10):
                frame = cam.read()
                if frame is not None:
                    raw = cam.last_raw
                    break
                time.sleep(0.1)
            model = getattr(cam, "model", None)
            sensor = f"{model}, {'autofocus' if cam.autofocus else 'fixed focus'}, " if model else ""
    except CameraError as e:
        return f"FAIL ({e})"
    if frame is None:
        return "FAIL (camera opened but gave no picture)"
    config.ensure_dirs()
    out = config.DATA_DIR / "hwtest.jpg"
    cv2.imwrite(str(out), frame)
    faces = Recognizer(FaceStore()).recognize(frame)
    who = ", ".join(f"{f.name or 'unknown'} {f.distance:.2f}" for f in faces) or "no face in view"
    extra = ""
    if raw is not None and raw is not frame:  # CAMERA_ENHANCE brightened this one
        raw_out = config.DATA_DIR / "hwtest-raw.jpg"
        cv2.imwrite(str(raw_out), raw)
        extra = f", before brightening: {raw_out.name}"
    return f"PASS ({sensor}{frame.shape[1]}x{frame.shape[0]}, {who}) -> {out}{extra}"


if __name__ == "__main__":
    sys.exit(main())
