"""Motion index over a window of phase residuals."""
import numpy as np


def index(window) -> float:
    """Mean over tones of the temporal standard deviation, in radians.

    window: (frames, features) residuals, oldest first.
    """
    w = np.asarray(window, dtype=np.float64)
    if w.shape[0] < 2:
        return 0.0
    return float(w.std(axis=0).mean())
