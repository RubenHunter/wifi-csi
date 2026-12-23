import socket
import struct

import numpy as np

from csi.rx import (
    frame_to_bytes,
    pack_csi,
    parse_frame,
    shape_lock,
    sock_records,
    unpack_csi,
)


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


def _read_pair(payload):
    client, peer = socket.socketpair()
    peer.sendall(payload)
    peer.close()
    try:
        return list(sock_records(client, None, "test"))
    finally:
        client.close()


def test_good_length_breaks_bad_length_streak():
    frame = frame_to_bytes(_rec(2437, 1, 1, 4, 1j))
    good = struct.pack(">H", len(frame)) + frame
    bad = struct.pack(">H", 0)
    recs = _read_pair(bad * 3 + good + bad * 3 + good)
    assert len(recs) == 2
    assert recs[0]["channel"] == 2437
    assert recs[1]["channel"] == 2437


def test_four_bad_lengths_in_a_row_stop_reader():
    frame = frame_to_bytes(_rec(2437, 1, 1, 4, 1j))
    good = struct.pack(">H", len(frame)) + frame
    bad = struct.pack(">H", 4097)
    recs = _read_pair(bad * 4 + good)
    assert recs == []


def test_every_iq_value_survives_a_round_trip():
    rng = np.random.default_rng(0)
    real, imag = rng.integers(-512, 512, (2, 3, 2, 114))
    csi = (real + 1j * imag).astype(np.complex64)
    csi[0, 0, :2] = [-512 + 511j, 511 - 512j]
    raw = pack_csi(csi)
    assert len(raw) == 1710
    assert np.array_equal(unpack_csi(raw, nc=2, nr=3, num_tones=114), csi)


def test_wire_order_is_imag_then_real_lowest_bit_first():
    raw = ((5 & 0x3FF) | ((-3 & 0x3FF) << 10)).to_bytes(3, "little")
    assert unpack_csi(raw, nc=1, nr=1, num_tones=1)[0, 0, 0] == -3 + 5j
