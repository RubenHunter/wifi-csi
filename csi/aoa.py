"""3-antenna angle-of-arrival from the inter-antenna phase ramp.

Cross-antenna products share one LO and one per-packet phase offset:

    phi_k = angle(sum_{tx,tones} h_k * conj(h_0)),  k = 1..n_ant-1

Idle phases are subtracted after calibration, so idle is 0 by construction.
Unwrapping the ramp and fitting the per-element phase u gives:

    theta = asin(u / (2*pi*d_lambda))

Linear array is front/back ambiguous; multipath biases the ramp; d_lambda
must be tuned once by hand.
"""
import numpy as np


class AoA:
    def __init__(self, d_lambda=0.5, n_ant=3, smooth=0.25, fs_hint=10.0):
        self.n_ant = n_ant
        self.d_lambda = d_lambda
        self.alpha = min(1.0, 1.0 / max(fs_hint * smooth, 1e-6))
        self.idle_phases = None
        self.angle = None
        self._cal_sum = np.zeros(n_ant - 1)
        self._cal_n = 0

    def _pair_phases(self, csi):
        h = np.asarray(csi, dtype=np.complex128)
        return np.array([np.angle(np.sum(h[k] * np.conj(h[0])))
                         for k in range(1, self.n_ant)])

    def calibrate(self, csi):
        self._cal_sum += self._pair_phases(csi)
        self._cal_n += 1

    def finish_calibration(self):
        if self._cal_n > 0:
            self.idle_phases = self._cal_sum / self._cal_n

    def update(self, csi):
        """Smoothed angle in radians. 0 until calibrated."""
        if self.idle_phases is None:
            return 0.0
        phases = self._pair_phases(csi) - self.idle_phases
        ramp = np.unwrap(np.concatenate([[0.0], phases]))
        per_element = float(ramp[-1]) / (self.n_ant - 1)
        sine = np.clip(per_element / (2 * np.pi * self.d_lambda), -1.0, 1.0)
        theta = float(np.arcsin(sine))
        if self.angle is None:
            self.angle = theta
        else:
            self.angle += self.alpha * (theta - self.angle)
        return self.angle
