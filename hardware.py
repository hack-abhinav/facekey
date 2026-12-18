"""
All GPIO hardware, driven through gpiozero.

On the Pi, gpiozero talks to the real pins (lgpio on a Pi 5).
On the Mac (MOCK_HARDWARE=true), every device is built on gpiozero's
MockFactory, so the exact same gpiozero code runs — only the pins are fake.
The ultrasonic sensor is simulated with gpiozero's MockTriggerPin: we set how
long the echo pulse lasts, and the real DistanceSensor code measures it.

Wiring summary (BCM numbers, see config.py):
    relay   GPIO17  active-LOW board -> 12 V solenoid (relay ON = unlocked);
                    OFF lets go of the pin (see OpenDrainRelay)
    green   GPIO27  on while unlocked
    red     GPIO22  on while locked
    buzzer  GPIO23  active buzzer
    button  GPIO24  exit button to GND (internal pull-up)
    sensor  TRIG GPIO5 / ECHO GPIO6
"""

from __future__ import annotations

import logging
import threading
import time
import warnings
from collections.abc import Callable

from gpiozero import LED, Button, Buzzer, DistanceSensor, OutputDevice
from gpiozero.exc import PWMSoftwareFallback

import config

log = logging.getLogger("hardware")

# gpiozero suggests the pigpio factory for DistanceSensor, but pigpio does not
# support the Pi 5. Software timing is plenty for a 50 cm wake-up threshold.
warnings.filterwarnings("ignore", category=PWMSoftwareFallback)

SPEED_OF_SOUND = 343.26  # m/s, same constant gpiozero uses
SENSOR_WARMUP_SECONDS = 3.0  # a wired sensor fills its queue in ~0.7 s


class OpenDrainRelay:
    """Active-low relay that is switched OFF by letting go of the pin, not by driving it HIGH.

    Most 5 V relay boards pull IN up to their own 5 V. A Pi pin only reaches 3.3 V,
    which many of those boards still read as "on", so the relay never releases and
    the solenoid stays powered. Letting go of the pin (input, no pull) lets the
    board pull IN up to 5 V by itself. ON still drives the pin LOW.
    """

    def __init__(self, pin: int, pin_factory=None):
        self._dev = OutputDevice(pin, active_high=False, initial_value=False, pin_factory=pin_factory)
        self.pin = self._dev.pin
        self.is_active = False
        self.off()

    def on(self) -> None:
        self.pin.function = "output"
        self.pin.state = 0
        self.is_active = True

    def off(self) -> None:
        self.pin.function = "input"
        self.pin.pull = "floating"
        self.is_active = False

    def close(self) -> None:
        self._dev.close()


class Hardware:
    """Owns every gpiozero device. The Door class decides what they do."""

    def __init__(self, mock: bool | None = None):
        self.mock = config.MOCK_HARDWARE if mock is None else mock
        factory = None
        self._sim_trigger = None

        if self.mock:
            from gpiozero.exc import DistanceSensorNoEcho
            from gpiozero.pins.mock import MockFactory, MockTriggerPin

            # The fake echo runs on a Python thread; if the Mac is busy for
            # 100 ms one reading is dropped. Harmless here, so don't warn.
            warnings.filterwarnings("ignore", category=DistanceSensorNoEcho)
            factory = MockFactory()
            # Pre-create the sensor pins so TRIG is a MockTriggerPin wired to ECHO.
            echo_pin = factory.pin(config.PIN_ECHO)
            self._sim_trigger = factory.pin(
                config.PIN_TRIG,
                pin_class=MockTriggerPin,
                echo_pin=echo_pin,
                echo_time=self._echo_time(config.SENSOR_MAX_DISTANCE_CM + 100),
            )

        self.factory = factory

        # initial_value=False -> relay OFF from the very first instant, so the
        # door never twitches open on boot.
        if config.RELAY_ACTIVE_LOW and config.RELAY_OPEN_DRAIN:
            self.relay = OpenDrainRelay(config.PIN_RELAY, pin_factory=factory)
        else:
            self.relay = OutputDevice(
                config.PIN_RELAY,
                active_high=not config.RELAY_ACTIVE_LOW,
                initial_value=False,
                pin_factory=factory,
            )
        self.green = LED(config.PIN_GREEN_LED, pin_factory=factory)
        self.red = LED(config.PIN_RED_LED, pin_factory=factory)
        self.buzzer = Buzzer(
            config.PIN_BUZZER,
            active_high=not config.BUZZER_ACTIVE_LOW,
            initial_value=False,
            pin_factory=factory,
        )
        self.button = Button(
            config.PIN_EXIT_BUTTON, pull_up=True, bounce_time=0.05, pin_factory=factory
        )
        self.sensor = DistanceSensor(
            echo=config.PIN_ECHO,
            trigger=config.PIN_TRIG,
            max_distance=config.SENSOR_MAX_DISTANCE_CM / 100,
            threshold_distance=config.DISTANCE_THRESHOLD_CM / 100,
            pin_factory=factory,
        )
        self._closed = False
        # DistanceSensor keeps a median of its last 9 readings. Until that queue
        # is full (~0.7 s), reads block and no in/out-of-range events fire, so
        # warm it up here. After this, events are real transitions. If no echo
        # ever comes back (sensor not wired, or broken), gpiozero's reads would
        # block forever, so wait a bounded time and carry on without it.
        if self._sensor_queue().full.wait(SENSOR_WARMUP_SECONDS):
            log.info("Hardware ready (%s pins), sensor reads %.0f cm",
                     "MOCK" if self.mock else "REAL", self.distance_cm())
        else:
            log.warning("Hardware ready (%s pins), but the distance sensor gives no readings "
                        "(not wired? check TRIG GPIO%d / ECHO GPIO%d). Carrying on: Telegram "
                        "works, the camera just won't wake by itself until the sensor answers.",
                        "MOCK" if self.mock else "REAL", config.PIN_TRIG, config.PIN_ECHO)

    # --- callbacks ------------------------------------------------------------
    # gpiozero runs these on its own background threads: keep them quick.

    def on_exit_button(self, fn: Callable[[], None]) -> None:
        self.button.when_pressed = fn

    def on_presence(self, fn: Callable[[float], None]) -> None:
        """fn(distance_cm) is called when someone comes within the threshold."""
        self.sensor.when_in_range = lambda: fn(self.distance_cm())

    def on_presence_gone(self, fn: Callable[[], None]) -> None:
        self.sensor.when_out_of_range = fn

    def _sensor_queue(self):
        # gpiozero's reading queue: its `full` event is set once the first median exists.
        return self.sensor._queue

    def sensor_ready(self) -> bool:
        """False until the sensor has produced readings (never, if it isn't wired)."""
        return self._sensor_queue().full.is_set()

    def distance_cm(self) -> float:
        """Distance in cm. Never blocks: with no readings yet, reports max range (nobody)."""
        if not self.sensor_ready():
            return float(config.SENSOR_MAX_DISTANCE_CM)
        return round(self.sensor.distance * 100, 1)

    def someone_present(self) -> bool:
        return self.sensor_ready() and self.sensor.in_range

    # --- buzzer patterns ------------------------------------------------------

    def beep_deny(self) -> None:
        """Three short beeps: access denied / approval timed out."""
        log.info("BUZZER: deny beeps")
        self.buzzer.beep(on_time=0.15, off_time=0.1, n=3, background=True)

    def alarm(self, seconds: float | None = None) -> None:
        """Rapid beeping for `seconds` (too many failed attempts)."""
        seconds = config.ALARM_SECONDS if seconds is None else seconds
        log.warning("BUZZER: ALARM for %gs", seconds)
        self.buzzer.beep(on_time=0.1, off_time=0.1, n=max(1, int(seconds / 0.2)), background=True)

    def silence(self) -> None:
        self.buzzer.off()

    # --- simulation (mock mode only) -----------------------------------------

    @staticmethod
    def _echo_time(cm: float) -> float:
        return (cm / 100) * 2 / SPEED_OF_SOUND

    def simulate_distance(self, cm: float) -> None:
        """Pretend an object is `cm` away from the ultrasonic sensor."""
        self._require_mock()
        self._sim_trigger.echo_time = self._echo_time(max(2.0, cm))
        log.info("SIM: object now at %g cm", cm)

    def simulate_button_press(self) -> None:
        """Press and release the exit button (fires the real gpiozero callback)."""
        self._require_mock()
        log.info("SIM: exit button pressed")
        pin = self.button.pin
        pin.drive_low()
        time.sleep(0.1)
        pin.drive_high()

    def _require_mock(self) -> None:
        if not self.mock:
            raise RuntimeError("simulation is only available with MOCK_HARDWARE=true")

    # --- introspection --------------------------------------------------------

    def status(self) -> dict:
        return {
            "relay": "ON" if self.relay.is_active else "OFF",
            "relay_pin": self._relay_pin_label(),
            "green_led": self.green.is_lit,
            "red_led": self.red.is_lit,
            "buzzer": self.buzzer.is_active,
            "button_pressed": self.button.is_pressed,
            "distance_cm": self.distance_cm(),
        }

    def _relay_pin_label(self) -> str:
        if isinstance(self.relay, OpenDrainRelay) and not self.relay.is_active:
            return "OPEN"  # released: the relay board pulls IN up to 5 V itself
        return "HIGH" if self.relay.pin.state else "LOW"

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.buzzer.off()  # stops gpiozero's background beep thread first
        except Exception:  # noqa: BLE001
            pass
        for dev in (self.sensor, self.button, self.buzzer, self.green, self.red, self.relay):
            try:
                dev.close()
            except Exception:
                log.exception("error closing %s", dev)
        if self.factory is not None:
            self.factory.close()
        log.info("Hardware closed")


class Door:
    """
    The lock itself. Locked = relay OFF (solenoid unpowered), red LED on.
    Unlocked = relay ON, green LED on, auto re-locks after N seconds.

    Thread-safe: WhatsApp, the exit button, face recognition and the auto-relock
    timer can all call it at the same time.
    """

    def __init__(self, hw: Hardware):
        self.hw = hw
        self._lock = threading.RLock()
        self._timer: threading.Timer | None = None
        self._generation = 0  # bumps on every change so stale timers do nothing
        self._locked = True
        self._unlocked_until = 0.0
        self._listeners: list[Callable[[bool, str, str | None], None]] = []
        self.lock(method="startup", quiet=True)

    # listeners get (locked, method, who) after every change
    def add_listener(self, fn: Callable[[bool, str, str | None], None]) -> None:
        self._listeners.append(fn)

    @property
    def is_locked(self) -> bool:
        return self._locked

    def seconds_left(self) -> float:
        with self._lock:
            return 0.0 if self._locked else max(0.0, self._unlocked_until - time.monotonic())

    def unlock(self, seconds: float | None = None, method: str = "manual", who: str | None = None) -> float:
        """Unlock for `seconds` (default UNLOCK_SECONDS), then re-lock automatically.
        Calling it again while open restarts the countdown. Returns the seconds used."""
        seconds = config.UNLOCK_SECONDS if seconds is None else float(seconds)
        seconds = max(0.5, min(seconds, config.MAX_UNLOCK_SECONDS))
        with self._lock:
            self._cancel_timer()
            self._generation += 1
            gen = self._generation
            was_locked = self._locked

            self.hw.relay.on()
            self.hw.red.off()
            self.hw.green.on()
            self._locked = False
            self._unlocked_until = time.monotonic() + seconds

            self._timer = threading.Timer(seconds, self._auto_relock, args=(gen,))
            self._timer.daemon = True
            self._timer.start()

        log.info(
            "%s UNLOCKED for %gs via %s%s",
            "DOOR" if was_locked else "DOOR still",
            seconds,
            method,
            f" ({who})" if who else "",
        )
        self._notify(False, method, who)
        return seconds

    def lock(self, method: str = "manual", who: str | None = None, quiet: bool = False) -> None:
        with self._lock:
            was_locked = self._set_locked()
        if not quiet:
            self._log_locked(method, was_locked)
            self._notify(True, method, who)

    def fail_safe(self) -> None:
        """Called on shutdown/crash. Must never raise."""
        try:
            self.lock(method="fail-safe")
        except Exception:
            log.exception("fail-safe lock() failed; forcing pins")
            for action in (self.hw.relay.off, self.hw.green.off, self.hw.red.on):
                try:
                    action()
                except Exception:  # noqa: BLE001
                    pass

    # --- internals ------------------------------------------------------------

    def _set_locked(self) -> bool:
        """Drive the pins to the locked state. Caller holds self._lock."""
        self._cancel_timer()
        self._generation += 1
        was_locked = self._locked
        self.hw.relay.off()
        self.hw.green.off()
        self.hw.red.on()
        self._locked = True
        self._unlocked_until = 0.0
        return was_locked

    @staticmethod
    def _log_locked(method: str, was_locked: bool) -> None:
        log.info("DOOR LOCKED via %s%s", method, " (was already locked)" if was_locked else "")

    def _auto_relock(self, gen: int) -> None:
        with self._lock:
            if gen != self._generation:  # someone locked/unlocked since; not our job
                return
            was_locked = self._set_locked()
        self._log_locked("auto-relock", was_locked)
        self._notify(True, "auto-relock", None)

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _notify(self, locked: bool, method: str, who: str | None) -> None:
        for fn in list(self._listeners):
            try:
                fn(locked, method, who)
            except Exception:
                log.exception("door listener failed")
