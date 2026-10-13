import numpy as np

def index(ph_win) -> float:
    w = np.asarray(ph_win, dtype=np.float64)
    if w.shape[0] < 2:
        return 0.0
    return float(w.std(axis=0).mean())
