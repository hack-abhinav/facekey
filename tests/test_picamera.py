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


def test_quality_controls_only_those_the_sensor_has(fake_picamera2, monkeypatch):
    monkeypatch.setattr(camera.config, "CAMERA_EV", 0.5)
    monkeypatch.setattr(camera.config, "CAMERA_SHARPNESS", 1.0)  # stock: not sent
    monkeypatch.setattr(camera.config, "CAMERA_MAX_EXPOSURE_MS", 100)
    made = fake_picamera2("imx219", {"NoiseReductionMode": (0, 4, 0), "Sharpness": (0, 16, 1),
                                     "ExposureValue": (-8, 8, 0), "FrameDurationLimits": (0, 1, 0)})
    with camera.PiCamera() as cam:
        assert not cam.autofocus
    # libcamera's draft enum isn't in the fake: falls back to HighQuality = 2
    assert made[0].set_calls == [{"NoiseReductionMode": 2, "ExposureValue": 0.5,
                                  "FrameDurationLimits": (33333, 100000)}]


def test_one_rejected_control_keeps_the_rest(fake_picamera2):

    made = fake_picamera2("imx708", {"AfMode": (0, 2, 0), "NoiseReductionMode": (0, 4, 0)})
    cam = camera.PiCamera()
    orig = FakePicamera2.set_controls

    def picky(self, ctrls):
        if "NoiseReductionMode" in ctrls:
            raise RuntimeError("not in this mode")
        orig(self, ctrls)

    FakePicamera2.set_controls = picky
    try:
        cam.open()
    finally:
        FakePicamera2.set_controls = orig
    assert cam.autofocus and made[0].set_calls == [{"AfMode": "continuous"}]
    cam.close()


def test_read_brightens_dark_frames_and_keeps_raw(fake_picamera2, monkeypatch):
    fake_picamera2("ov5647", {})
    dark = np.full((480, 640, 3), 25, np.uint8)
    monkeypatch.setattr(FakePicamera2, "capture_array", lambda self, name: dark.copy())
    with camera.PiCamera() as cam:
        monkeypatch.setattr(camera.config, "CAMERA_ENHANCE", True)
        out = cam.read()
        assert out.mean() > 60 and cam.last_raw.mean() == 25
        monkeypatch.setattr(camera.config, "CAMERA_ENHANCE", False)
        assert cam.read().mean() == 25


def test_module_3_focus_can_be_locked(fake_picamera2, monkeypatch):
    monkeypatch.setattr(camera.config, "CAMERA_FOCUS_CM", 50)
    made = fake_picamera2("imx708", {"AfMode": (0, 2, 0), "LensPosition": (0.0, 15.0, 1.0)})
    with camera.PiCamera() as cam:
        assert not cam.autofocus
    assert made[0].set_calls == [{"AfMode": 0, "LensPosition": 2.0}]
