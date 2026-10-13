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
        self.cal_phi = None
        self._cal_acc = None
        self._cal_n = 0
        self.angle = None
        self.peak = 0.0
        self.alpha = min(1.0, 1.0 / max(fs_hint * smooth, 1e-6))

    def _pair_phases(self, h):
        x = h[0]
        return np.array([np.angle(np.sum(h[k] * np.conj(x)))
                         for k in range(1, self.n_ant)])

    def calibrate(self, csi):
        h = np.asarray(csi, dtype=np.complex128)
        p = self._pair_phases(h)
        if self._cal_acc is None:
            self._cal_acc = np.zeros_like(p)
            self._cal_n = 0
        self._cal_acc += p
        self._cal_n += 1

    def finish_calibration(self):
        if self._cal_acc is not None and self._cal_n > 0:
            self.cal_phi = self._cal_acc / self._cal_n

    def update(self, csi):
        if self.cal_phi is None:
            return 0.0
        h = np.asarray(csi, dtype=np.complex128)
        p = np.asarray(self._pair_phases(h)) - self.cal_phi
        ramp = np.unwrap(np.concatenate([[0.0], p]))
        u = float(ramp[-1]) / (self.n_ant - 1)
        s = np.clip(u / (2 * np.pi * self.d_lambda), -1.0, 1.0)
        th = float(np.arcsin(s))
        if self.angle is None:
            self.angle = th
        else:
            self.angle += self.alpha * (th - self.angle)
        self.peak = abs(s)
        return self.angle
