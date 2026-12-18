"""Door + mock hardware behaviour (Phase 1)."""

import threading
import time

import config


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_starts_locked_with_relay_pin_released(hw, door):
    s = hw.status()
    assert door.is_locked
    assert s["relay"] == "OFF"
    assert s["relay_pin"] == "OPEN"  # active-low board, pin let go = relay off = locked
    assert hw.relay.pin.function == "input" and hw.relay.pin.pull == "floating"
    assert s["red_led"] and not s["green_led"]


def test_unlock_then_auto_relock(hw, door):
    door.unlock(0.6, method="test")
    s = hw.status()
    assert not door.is_locked
    assert s["relay"] == "ON" and s["relay_pin"] == "LOW"
    assert s["green_led"] and not s["red_led"]
    assert wait_for(lambda: door.is_locked, timeout=2)
    s = hw.status()
    assert s["relay_pin"] == "OPEN" and s["red_led"] and not s["green_led"]


def test_unlock_drives_relay_pin_low(hw, door):
    door.unlock(5)
    assert hw.relay.pin.function == "output" and hw.relay.pin.state == 0
    door.lock()
    assert hw.relay.pin.function == "input"


def test_push_pull_relay_when_open_drain_is_off(monkeypatch):
    monkeypatch.setattr(config, "RELAY_OPEN_DRAIN", False)
    from hardware import Door, Hardware
    h = Hardware(mock=True)
    d = Door(h)
    try:
        assert h.status()["relay_pin"] == "HIGH"
        d.unlock(5)
        assert h.status()["relay_pin"] == "LOW"
        d.lock()
        assert h.status()["relay_pin"] == "HIGH"
    finally:
        d.fail_safe()
        h.close()


def test_second_unlock_restarts_countdown(door):
    door.unlock(0.6)
    time.sleep(0.4)
    door.unlock(0.6)  # restart: should still be open at t=0.8 s
    time.sleep(0.4)
    assert not door.is_locked
    assert wait_for(lambda: door.is_locked, timeout=2)


def test_manual_lock_cancels_timer(door):
    events = []
    door.add_listener(lambda locked, method, who: events.append((locked, method)))
    door.unlock(0.5, method="test")
    door.lock(method="test")
    time.sleep(0.8)
    assert events == [(False, "test"), (True, "test")]  # no extra auto-relock


def test_unlock_is_capped(door, monkeypatch):
    monkeypatch.setattr(config, "MAX_UNLOCK_SECONDS", 1)
    assert door.unlock(500) == 1


def test_exit_button_unlocks(hw, door):
    pressed = threading.Event()
    hw.on_exit_button(lambda: (door.unlock(method="button"), pressed.set()))
    hw.simulate_button_press()
    assert pressed.wait(1)
    assert not door.is_locked


def test_distance_sensor_presence(hw):
    near = threading.Event()
    gone = threading.Event()
    hw.on_presence(lambda cm: near.set())
    hw.on_presence_gone(gone.set)
    hw.simulate_distance(25)
    assert near.wait(4), f"no presence event, distance={hw.distance_cm()}"
    assert hw.distance_cm() < config.DISTANCE_THRESHOLD_CM
    hw.simulate_distance(150)
    assert gone.wait(4)


def test_fail_safe_locks(hw, door):
    door.unlock(5)
    door.fail_safe()
    s = hw.status()
    assert door.is_locked and s["relay"] == "OFF" and s["red_led"]


def test_unwired_sensor_does_not_block(monkeypatch):
    """No echo ever comes back (sensor not wired): startup and every read must still return."""
    import hardware
    from gpiozero.pins.mock import MockTriggerPin

    monkeypatch.setattr(MockTriggerPin, "_echo", lambda self: None)  # echo pin never goes high
    monkeypatch.setattr(hardware, "SENSOR_WARMUP_SECONDS", 0.5)
    start = time.monotonic()
    h = hardware.Hardware(mock=True)
    try:
        assert time.monotonic() - start < 3
        assert not h.sensor_ready()
        assert h.distance_cm() == config.SENSOR_MAX_DISTANCE_CM
        assert not h.someone_present()
        assert h.status()["distance_cm"] == config.SENSOR_MAX_DISTANCE_CM
    finally:
        h.close()
