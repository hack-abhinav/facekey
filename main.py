"""
FaceKey entry point.

Hardware + door + simulator, Telegram bot (AI assistant, voice in and out),
sensor -> camera -> face recognition + liveness, visitor approvals + alarm,
Firestore logging, and the door panel / debug server.
Phase 4 adds the camera/sensor loop here.

Fail-safe: however the program ends (Ctrl+C, `systemctl stop`, an exception
in main or in any thread), the door is locked and the red LED turned on before
the pins are released. Once the process is gone the pins float, the relay drops
out and the solenoid stays locked (fail-secure).
"""

from __future__ import annotations

import atexit
import logging
import signal
import sys
import threading
import time

import config
from hardware import Door, Hardware

log = logging.getLogger("main")

CLEANUP_EVERY_SECONDS = 3600


def main() -> int:
    config.setup_logging()
    config.ensure_dirs()
    log.info("FaceKey starting\n%s", config.summary())

    hw = Hardware()
    door = Door(hw)
    stop = threading.Event()
    shut_down = threading.Event()
    cleanups: list[tuple[str, callable]] = []  # run in reverse order on shutdown

    def shutdown() -> None:
        """Idempotent: lock the door FIRST, then stop everything else."""
        if shut_down.is_set():
            return
        shut_down.set()
        log.info("Shutting down: locking door")
        door.fail_safe()
        for name, fn in reversed(cleanups):
            try:
                fn()
            except Exception:
                log.exception("error stopping %s", name)
        hw.close()

    atexit.register(shutdown)  # safety net if something skips the finally below

    def on_signal(signum, _frame) -> None:
        log.info("%s received", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)  # systemctl stop

    def on_thread_crash(args: threading.ExceptHookArgs) -> None:
        log.critical(
            "thread %s crashed — locking door",
            args.thread.name if args.thread else "?",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )
        door.fail_safe()

    threading.excepthook = on_thread_crash

    try:
        # --- storage + command handler --------------------------------------------------
        import ai
        import bot
        import camera
        from agent import Agent, AgentContext
        from commands import CommandHandler
        from db import get_db
        from recognizer import FaceStore, Recognizer
        from visitors import VisitorDesk
        from watcher import FaceWatcher

        db = get_db()
        cleanups.append(("database", db.close))
        handler = CommandHandler(door, hw, db)
        telegram = bot.TelegramBot(handler)

        # --- visitors the owner decides on (photo + ✅/❌, 2-min timeout, 3-strike alarm) -------
        desk = VisitorDesk(hw, door, db, notify=telegram, describe=ai.describe_image)
        handler.visitors = desk
        telegram.desk = desk
        cleanups.append(("visitors", desk.stop))

        # --- face recognition: sensor wakes the camera ---------------------------------------
        store = FaceStore()
        log.info("Known faces: %s", ", ".join(store.names()) or "nobody yet (send 'enroll <name>')")
        watcher = FaceWatcher(hw, door, db, Recognizer(store), notify=telegram,
                              on_visitor=desk.handle_visitor)
        handler.enroller = watcher.request_enroll
        telegram.watcher = watcher

        # --- AI assistant for free-form requests ("send a photo", "how often did Ravi come?") ----
        telegram.agent = Agent(AgentContext(hw, door, db, watcher=watcher, desk=desk, bot=telegram))

        # --- hardware wiring -------------------------------------------------------------
        def on_exit_button() -> None:
            door.unlock(method="button")
            db.log_access("exit button", "unlocked", "button")

        hw.on_exit_button(on_exit_button)

        def on_presence(distance_cm: float) -> None:
            log.info("Someone at the door (%.0f cm) -> waking the camera", distance_cm)
            watcher.wake(distance_cm)

        hw.on_presence(on_presence)
        hw.on_presence_gone(lambda: log.info("Nobody near the door any more"))
        if hw.someone_present():  # already standing there at boot: no edge will fire
            on_presence(hw.distance_cm())

        sim = None
        if hw.mock:
            from simulator import KeyboardSimulator

            sim = KeyboardSimulator(hw, door, stop, db=db, watcher=watcher)

        # --- door panel + debug server (localhost unless FLASK_HOST + PANEL_KEY) ---------------
        panel_ctx = {"hw": hw, "door": door, "db": db, "watcher": watcher, "desk": desk}
        try:
            server = bot.BotServer(bot.create_app(sim, panel_ctx))
        except (OSError, SystemExit) as e:  # werkzeug calls sys.exit() when the port is busy
            log.critical("cannot listen on port %d (%s). Is FaceKey already running in another "
                         "terminal? Stop it, or change FLASK_PORT in .env.", config.FLASK_PORT, e)
            return 1
        server.start()
        cleanups.append(("flask", server.stop))

        # --- camera loop + Telegram bot (polls Telegram: no public URL needed) ------------------
        watcher.start()
        cleanups.append(("camera", watcher.stop))   # closes the camera on shutdown
        cleanups.append(("telegram", telegram.stop))
        threading.Thread(target=telegram.start, name="tg-start", daemon=True).start()
        threading.Thread(target=ai.check, name="ai-check", daemon=True).start()

        camera.cleanup_snapshots()
        if sim is not None:
            sim.start()

        log.info("FaceKey running. Ctrl+C to stop.")
        next_cleanup = time.monotonic() + CLEANUP_EVERY_SECONDS
        while not stop.wait(0.5):
            if time.monotonic() >= next_cleanup:
                camera.cleanup_snapshots()
                next_cleanup = time.monotonic() + CLEANUP_EVERY_SECONDS
        return 0
    except Exception:
        log.exception("FaceKey crashed")
        return 1
    finally:
        shutdown()


if __name__ == "__main__":
    sys.exit(main())
