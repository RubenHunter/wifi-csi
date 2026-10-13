"""Experimental zone correlator. Left/right is not proven on live CSI."""
import numpy as np


class Zone:
    def __init__(self, n_ant=3, n_tones=114, smooth=0.5, fs_hint=10.0,
                 conf_min=0.4):
        self.n_ant = n_ant
        self.n_tones = n_tones
        self.templates = {}
        self._cal = {}
        self.cur = None
        self.alpha = min(1.0, 1.0 / max(fs_hint * smooth, 1e-6))
        self.conf_min = conf_min
        self.zone = None
        self.conf = 0.0

    def _vec(self, csi):
        h = np.asarray(csi, dtype=np.complex128)
        a0 = h[0]
        den = np.abs(a0) ** 2 + 1e-12
        return np.stack([h[k] * np.conj(a0) / den
                         for k in range(1, self.n_ant)]).ravel()

    def calibrate(self, label, csi):
        v = self._vec(csi)
        if label not in self._cal:
            self._cal[label] = v.copy()
        else:
            self._cal[label] += v

    def finish_calibration(self, label):
        if label in self._cal:
            v = self._cal[label]
            n = float(np.linalg.norm(v))
            if n > 0:
                self.templates[label] = v / n
            self._cal.pop(label)

    def has_templates(self):
        return len(self.templates) > 0

    def update(self, csi) -> tuple[str | None, float]:
        v = self._vec(csi)
        if self.cur is None:
            self.cur = v.copy()
        else:
            self.cur += self.alpha * (v - self.cur)
        self.zone = None
        self.conf = 0.0
        if not self.templates:
            return None, 0.0
        n = float(np.linalg.norm(self.cur))
        if n <= 0:
            return None, 0.0
        best = None
        for label, tmpl in self.templates.items():
            c = float(np.abs(np.vdot(self.cur, tmpl))) / n
            if c > self.conf:
                self.conf = c
                best = label
        if best is not None and self.conf >= self.conf_min:
            self.zone = best
            return best, self.conf
        return None, self.conf
