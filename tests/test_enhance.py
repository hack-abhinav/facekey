"""enhance.py: brighten only too-dark faces for recognition; snapshots get more."""

import numpy as np

import enhance


def _frame(centre: int, edges: int):
    f = np.full((480, 640, 3), edges, np.uint8)
    f[120:360, 160:480] = centre
    return f


def test_well_lit_frame_is_untouched():
    f = _frame(140, 140)
    assert enhance.lift(f) is f


def test_dark_frame_is_brightened():
    out = enhance.lift(_frame(30, 30))
    assert out.shape == (480, 640, 3) and out.dtype == np.uint8
    assert 70 < out[240, 320].mean() < 140


def test_backlit_face_is_brightened_despite_bright_background():
    # bright window behind, dark face in the middle: whole-frame average looks fine
    out = enhance.lift(_frame(40, 250))
    assert out[240, 320].mean() > 70


def test_lift_gamma_limits():
    assert enhance.lift_gamma(200) == 1.0
    assert enhance.lift_gamma(0) == 1.0
    assert 0.45 <= enhance.lift_gamma(5) < enhance.lift_gamma(60) < 1.0


def test_bad_input_passes_through():
    assert enhance.lift(None) is None
    gray = np.zeros((10, 10), np.uint8)
    assert enhance.for_people(gray) is gray


def test_for_people_keeps_shape_and_adds_contrast():
    rng = np.random.default_rng(0)
    f = np.clip(rng.normal(120, 8, (480, 640, 3)), 0, 255).astype(np.uint8)
    out = enhance.for_people(f)
    assert out.shape == f.shape and out.dtype == np.uint8
    assert out.std() > f.std()
