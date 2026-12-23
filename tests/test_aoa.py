import numpy as np

from csi.aoa import AoA


def _steer(theta, n_ant=3, nt=8, d_lambda=0.5):
    k = np.arange(n_ant) * 2 * np.pi * d_lambda * np.sin(theta)
    h = np.exp(1j * k)[:, None, None] * np.ones((n_ant, 1, nt))
    return h


def test_recovers_angle_after_calibration():
    aoa = AoA(d_lambda=0.5, n_ant=3, smooth=0.01, fs_hint=1000)
    idle = _steer(0.0)
    for _ in range(5):
        aoa.calibrate(idle)
    aoa.finish_calibration()
    got = aoa.update(_steer(np.deg2rad(20)))
    assert abs(got - np.deg2rad(20)) < np.deg2rad(3)
    assert not hasattr(aoa, "theta")
