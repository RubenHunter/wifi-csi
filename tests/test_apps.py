import numpy as np

from apps.radar import link_bars
from apps.vital import frame_scalar


def test_link_bars_follow_shape():
    bars = link_bars([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], nr=3, nc=2)
    assert len(bars) == 6
    assert bars[0]["label"] == "TX0→RX0"
    assert bars[1]["label"] == "TX1→RX0"
    assert bars[2]["label"] == "TX0→RX1"


def test_frame_scalar_sees_common_phase_offset():
    t = np.linspace(-0.4, 0.4, 8)
    csi = np.exp(1j * t)[None, None, :].repeat(2, axis=0)
    offset = 0.5
    shifted = csi * np.exp(1j * offset)
    delta = frame_scalar(shifted) - frame_scalar(csi)
    assert abs(delta) > 0.2
