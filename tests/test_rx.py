import numpy as np
from csi.rx import frame_to_bytes, parse_frame, shape_lock

def _rec(channel, nr, nc, nt, value):
    csi = np.full((nr, nc, nt), value, dtype=np.complex64)
    return dict(
        tstamp=1, channel=channel, rate=140, chanbw=0,
        num_tones=nt, nr=nr, nc=nc,
        rssi=40, rssi0=40, rssi1=38, rssi2=36,
        noise=30, phyerr=0, csi=csi, payload=b"hi")

def test_round_trip_keeps_iq():
    rec = _rec(2437, 2, 2, 56, 3 + 4j)
    parsed = parse_frame(frame_to_bytes(rec))
    assert parsed["channel"] == 2437
    assert parsed["nr"] == 2 and parsed["nc"] == 2
    assert parsed["csi"].shape == (2, 2, 56)
    assert parsed["csi"][0, 0, 0] == 3 + 4j
    assert parsed["payload"] == b"hi"

def test_negative_10bit():
    rec = _rec(2437, 1, 1, 4, -12 + 7j)
    parsed = parse_frame(frame_to_bytes(rec))
    assert parsed["csi"][0, 0, 0] == -12 + 7j

def test_shape_lock_drops_minority():
    frames = [_rec(2437, 2, 2, 56, 1j)] * 4 + [_rec(5180, 3, 2, 114, 1j)]
    out = list(shape_lock(iter(frames), warmup=5))
    assert all(r["channel"] == 2437 for r in out)
    assert len(out) == 4
