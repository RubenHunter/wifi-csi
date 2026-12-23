import numpy as np

from csi.motion import index
from csi.phase import sanitize


def test_sanitize_removes_slope_and_mean():
    nt = 56
    t = np.arange(nt)
    slope = 0.15 * (t - t.mean())
    csi = np.exp(1j * slope)[None, None, :]
    residual = sanitize(csi).reshape(1, 1, nt)
    assert abs(residual.mean()) < 1e-6
    assert residual.std() < 1e-6


def test_motion_index_quiet_vs_moving():
    quiet = np.zeros((20, 8))
    moving = np.random.default_rng(0).normal(0, 0.2, (20, 8))
    assert index(quiet) == 0.0
    assert index(moving) > 0.1
    assert index(np.zeros((1, 8))) == 0.0
