"""
Keyboard simulator for MOCK_HARDWARE mode (your Mac).

Type a command and press Enter to press the exit button, walk up to the
distance sensor, unlock/lock the door, sound the buzzer, etc. Everything goes
through the real gpiozero devices (on mock pins), so the same callbacks fire
as on the Pi.

`handle(line)` returns a text reply, so Phase 2 can reuse it for a debug HTTP
endpoint.
"""

from __future__ import annotations

import logging
import os
import select
import sys
import threading

import config
from hardware import Door, Hardware

log = logging.getLogger("sim")

HELP = """\
Keyboard simulator — type a command, press Enter:
  s            status of door + every pin
  u [sec]      unlock (default {unlock:g}s)       l     lock now
  b            press the inside EXIT button
  n [cm]       someone walks up (default 30 cm)    f     they walk away (150 cm)
  w            wake the camera now (as if the sensor fired)
  d <cm>       set an exact sensor distance
  beep         deny beeps                           alarm [sec]   alarm
  h            this help                            q     quit (door locks)
"""


class KeyboardSimulator(threading.Thread):
    def __init__(self, hw: Hardware, door: Door, stop: threading.Event, db=None, watcher=None):
        super().__init__(name="keyboard-sim", daemon=True)
        self.hw = hw
        self.door = door
        self.stop = stop
        self.db = db
        self.watcher = watcher
        self._lock = threading.Lock()  # keyboard and /debug/sim may call handle() together

    # --- command handling (no I/O, reusable) ----------------------------------

    def handle(self, line: str) -> str:
        with self._lock:
            return self._handle(line)

    def _handle(self, line: str) -> str:
        parts = line.strip().split()
        if not parts:
            return ""
        cmd, args = parts[0].lower(), parts[1:]

        def num(default: float | None) -> float | None:
            return float(args[0]) if args else default

        try:
            if cmd in ("h", "help", "?"):
                return HELP.format(unlock=config.UNLOCK_SECONDS)
            if cmd in ("s", "status"):
                return self.status_line()
            if cmd in ("u", "unlock"):
                secs = self.door.unlock(num(None), method="keyboard")
                if self.db:
                    self.db.log_access("keyboard", "unlocked", "keyboard")
                return f"unlocked for {secs:g}s"
            if cmd in ("l", "lock"):
                self.door.lock(method="keyboard")
                if self.db:
                    self.db.log_access("keyboard", "locked", "keyboard")
                return "locked"
            if cmd in ("b", "button"):
                self.hw.simulate_button_press()
                return "exit button pressed"
            if cmd in ("n", "near"):
                self.hw.simulate_distance(num(30))
                return "person walking up… (sensor reacts within ~1 s)"
            if cmd in ("f", "far"):
                self.hw.simulate_distance(150)
                return "person walked away"
            if cmd in ("d", "dist", "distance"):
                if not args:
                    return "usage: d <cm>"
                self.hw.simulate_distance(num(None))
                return f"distance set to {args[0]} cm"
            if cmd in ("w", "wake"):
                if self.watcher is None:
                    return "no camera watcher running"
                self.watcher.wake()
                return f"camera on for {config.CAMERA_ACTIVE_SECONDS:g}s: look at the webcam"
            if cmd == "beep":
                self.hw.beep_deny()
                return "deny beeps"
            if cmd == "alarm":
                self.hw.alarm(num(5))
                return "alarm sounding"
            if cmd in ("q", "quit", "exit"):
                self.stop.set()
                return "quitting…"
        except ValueError:
            return f"bad number in: {line.strip()!r}"
        return f"unknown command {cmd!r} — type h for help"

    def status_line(self) -> str:
        s = self.hw.status()
        door = "LOCKED" if self.door.is_locked else f"UNLOCKED ({self.door.seconds_left():.1f}s left)"
        on = lambda b: "ON " if b else "off"
        return (
            f"DOOR {door} | relay {s['relay']} (GPIO{config.PIN_RELAY} {s['relay_pin']}) | "
            f"green {on(s['green_led'])} | red {on(s['red_led'])} | buzzer {on(s['buzzer'])} | "
            f"distance {s['distance_cm']:.0f} cm"
        )

    # --- terminal loop -----------------------------------------------------------

    def run(self) -> None:
        print(HELP.format(unlock=config.UNLOCK_SECONDS), flush=True)
        self._prompt()
        try:
            fd = sys.stdin.fileno()
        except (OSError, ValueError, AttributeError):
            log.info("no usable stdin — keyboard simulator off")
            return
        pending = b""
        while not self.stop.is_set():
            # Poll the raw fd instead of blocking in input(): this thread can
            # notice `stop` and exit cleanly on Ctrl+C, and pasted/piped lines
            # are never stuck in a Python-side buffer.
            try:
                ready, _, _ = select.select([fd], [], [], 0.5)
                if not ready:
                    continue
                chunk = os.read(fd, 4096)
            except OSError:
                log.info("stdin unavailable — keyboard simulator off")
                return
            if not chunk:  # EOF (Ctrl+D or piped input finished)
                log.info("stdin closed — keyboard simulator off (Ctrl+C to quit)")
                return
            pending += chunk
            while b"\n" in pending and not self.stop.is_set():
                raw, pending = pending.split(b"\n", 1)
                reply = self.handle(raw.decode(errors="replace"))
                if reply:
                    print(reply, flush=True)
                if not self.stop.is_set():
                    self._prompt()

    @staticmethod
    def _prompt() -> None:
        print("sim> ", end="", flush=True)
