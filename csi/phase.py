"""Per-frame CSI phase sanitization."""
import numpy as np


def sanitize(csi):
    """Unwrap each link across tones, subtract linear slope and mean, ravel.

    SpotFi-style: slope is SFO, mean is CFO. Residual length is nr*nc*nt.
    """
    ph = np.angle(csi)
    nr, nc, nt = ph.shape
    out = np.empty_like(ph)
    t = np.arange(nt, dtype=np.float64)
    t2 = t - t.mean()
    den = float(np.dot(t2, t2))
    for r in range(nr):
        for c in range(nc):
            u = np.unwrap(ph[r, c])
            slope = np.dot(t2, u) / den
            out[r, c] = u - slope * t2 - u.mean()
    return out.ravel()
