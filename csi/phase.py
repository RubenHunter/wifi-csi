"""Per-frame CSI phase sanitization."""
import numpy as np


def sanitize(csi):
    """Unwrap each link across tones, subtract linear slope and mean, ravel.

    SpotFi-style: slope is SFO, mean is CFO. Residual length is nr*nc*nt.
    """
    phase = np.angle(csi)
    nr, nc, nt = phase.shape
    out = np.empty_like(phase)
    tone = np.arange(nt, dtype=np.float64)
    tone -= tone.mean()
    tone_power = float(np.dot(tone, tone))
    for r in range(nr):
        for c in range(nc):
            unwrapped = np.unwrap(phase[r, c])
            slope = np.dot(tone, unwrapped) / tone_power
            out[r, c] = unwrapped - slope * tone - unwrapped.mean()
    return out.ravel()
