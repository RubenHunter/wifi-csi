import numpy as np
from csi.zone import Zone

def _pose(phase, n_ant=3, nt=8):
    h = np.ones((n_ant, 1, nt), dtype=np.complex128)
    for k in range(1, n_ant):
        h[k] *= np.exp(1j * phase * k)
    return h

def test_separates_three_poses():
    z = Zone(n_ant=3, n_tones=8, smooth=1.0, fs_hint=1, conf_min=0.3)
    for label, phase in (("LEFT", -0.5), ("CENTER", 0.0), ("RIGHT", 0.5)):
        for _ in range(3):
            z.calibrate(label, _pose(phase))
        z.finish_calibration(label)
    hits = 0
    for label, phase in (("LEFT", -0.5), ("CENTER", 0.0), ("RIGHT", 0.5)):
        for _ in range(5):
            got, _ = z.update(_pose(phase))
            hits += got == label
    assert hits >= 12
