"""Experimental zone correlator. Left/right is not proven on live CSI."""
import numpy as np


class Zone:
    def __init__(self, n_ant=3, smooth=0.5, fs_hint=10.0, conf_min=0.4):
        self.n_ant = n_ant
        self.alpha = min(1.0, 1.0 / max(fs_hint * smooth, 1e-6))
        self.conf_min = conf_min
        self.templates = {}
        self._cal = {}
        self._smoothed = None

    def _vec(self, csi):
        """Every antenna relative to antenna 0, which cancels common phase."""
        h = np.asarray(csi, dtype=np.complex128)
        ref = h[0]
        power = np.abs(ref) ** 2 + 1e-12
        return np.stack([h[k] * np.conj(ref) / power
                         for k in range(1, self.n_ant)]).ravel()

    def calibrate(self, label, csi):
        self._cal[label] = self._cal.get(label, 0) + self._vec(csi)

    def finish_calibration(self, label):
        """Turn the frames collected for label into a unit template."""
        if label not in self._cal:
            return
        total = self._cal.pop(label)
        norm = float(np.linalg.norm(total))
        if norm > 0:
            self.templates[label] = total / norm

    def update(self, csi) -> tuple[str | None, float]:
        """Best matching label and its correlation. Label is None if weak."""
        vec = self._vec(csi)
        if self._smoothed is None:
            self._smoothed = vec
        else:
            self._smoothed += self.alpha * (vec - self._smoothed)
        norm = float(np.linalg.norm(self._smoothed))
        if not self.templates or norm <= 0:
            return None, 0.0
        best, conf = None, 0.0
        for label, template in self.templates.items():
            score = float(np.abs(np.vdot(self._smoothed, template))) / norm
            if score > conf:
                best, conf = label, score
        if conf < self.conf_min:
            best = None
        return best, conf
