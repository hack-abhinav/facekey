"""PiCamera with a fake picamera2: fixed-focus cameras (v1.3 / V2) vs Camera Module 3."""

import sys
import types

import numpy as np
import pytest

import camera


class FakePicamera2:
    model = "ov5647"
    controls_supported: dict = {}

    def __init__(self):
        self.camera_properties = {"Model": self.model}
        self.camera_controls = dict(self.controls_supported)
        self.set_calls = []
        self.started = self.closed = False

    def create_video_configuration(self, main):
        return {"main": main}

    def configure(self, cfg):
        self.cfg = cfg

    def start(self):
        self.started = True

    def set_controls(self, ctrls):
        unknown = [k for k in ctrls if k not in self.camera_controls]
        if unknown:  # what real picamera2 does for a control the sensor doesn't have
            raise RuntimeError(f"Control {unknown[0]} is not advertised by libcamera")
        self.set_calls.append(ctrls)

    def capture_array(self, name):
        return np.zeros((480, 640, 3), np.uint8)

    def stop(self):
        self.started = False

    def close(self):
        self.closed = True


@pytest.fixture
def fake_picamera2(monkeypatch):
    made = []

    def install(model, controls_supported):
        cls = type("Picamera2", (FakePicamera2,), {"model": model,
                                                   "controls_supported": controls_supported})

        def factory():
            made.append(cls())
            return made[-1]

        monkeypatch.setitem(sys.modules, "picamera2", types.SimpleNamespace(Picamera2=factory))
        enum = types.SimpleNamespace(Continuous="continuous")
        monkeypatch.setitem(sys.modules, "libcamera",
                            types.SimpleNamespace(controls=types.SimpleNamespace(AfModeEnum=enum)))
        return made

    monkeypatch.setattr(camera.time, "sleep", lambda s: None)
    return install


def test_camera_v13_ov5647_is_fixed_focus(fake_picamera2):
    made = fake_picamera2("ov5647", {"ExposureTime": (1, 1, 1)})
    cam = camera.PiCamera()
    cam.open()
    assert cam.is_open and cam.model == "ov5647" and not cam.autofocus
    assert made[0].set_calls == []          # never asks a fixed-focus sensor for autofocus
    assert cam.read().shape == (480, 640, 3)
    cam.close()
    assert made[0].closed and not cam.is_open


def test_camera_module_3_turns_on_autofocus(fake_picamera2):
    made = fake_picamera2("imx708", {"AfMode": (0, 2, 0)})
    with camera.PiCamera() as cam:
        assert cam.model == "imx708" and cam.autofocus
        assert made[0].set_calls == [{"AfMode": "continuous"}]
