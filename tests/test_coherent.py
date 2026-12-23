import numpy as np

from csi.bands import load
from csi.coherent import RESYNC_AFTER, CoherentResidual, residual_for, subcarriers
from csi.motion import index
from csi.phase import sanitize

SHAPE = (3, 2, 114)
K = subcarriers(114)


def _room(seed):
    """A smooth multipath channel, without the HT40 rotation."""
    rng = np.random.default_rng(seed)
    delays = rng.uniform(0, 0.15, 4)
    gains = rng.normal(size=(*SHAPE[:2], 4)) + 1j * rng.normal(size=(*SHAPE[:2], 4))
    gains[..., 0] = 2.0
    return gains @ np.exp(-1j * np.outer(delays, K))


def _receive(room, rng, noise=0.03):
    """What the radio reports: rotation, timing, carrier, gain, and noise."""
    slope = rng.normal(0, 0.02, (*SHAPE[:2], 1))
    offset = rng.uniform(-np.pi, np.pi, (*SHAPE[:2], 1))
    gain = rng.uniform(80, 150, (*SHAPE[:2], 1))
    h = room * np.where(K > 0, 1j, 1) * np.exp(1j * (slope * K + offset))
    scale = noise * np.abs(room).mean()
    h = h + scale * (rng.normal(size=SHAPE) + 1j * rng.normal(size=SHAPE))
    return (gain * h).astype(np.complex64)


def test_subcarriers_skip_the_dc_gap():
    assert len(subcarriers(114)) == 114
    assert list(subcarriers(114)[56:58]) == [-2, 2]
    assert list(subcarriers(56)[27:29]) == [-1, 1]


def _worst_link(residual, frames):
    links = np.array([residual(f) for f in frames]).reshape(len(frames), -1, SHAPE[-1])
    return max(index(links[:, i]) for i in range(links.shape[1]))


def test_still_room_is_quiet_where_sanitize_slips():
    rng = np.random.default_rng(0)
    room = _room(1)
    frames = [_receive(room, rng) for _ in range(300)]
    tracker = CoherentResidual()
    assert _worst_link(tracker, frames) < 0.05
    assert _worst_link(sanitize, frames) > 0.1
    assert tracker.rejected == 0


def test_reads_a_phase_change_in_radians():
    rng = np.random.default_rng(0)
    flat = np.ones(SHAPE, dtype=complex)
    bump = 0.1 * np.cos(2 * np.pi * K / 58)
    tracker = CoherentResidual()
    tracker(_receive(flat, rng, noise=0))
    got = tracker(_receive(flat * np.exp(1j * bump), rng, noise=0)).reshape(SHAPE)
    assert np.allclose(got, bump - bump.mean(), atol=0.005)


def test_drops_foreign_frames_and_keeps_its_reference():
    rng = np.random.default_rng(0)
    ours, neighbour = _room(1), _room(2)
    tracker = CoherentResidual()
    results = [
        tracker(_receive(neighbour if i % 10 == 9 else ours, rng)) for i in range(200)]
    dropped = [i for i, r in enumerate(results) if r is None]
    assert dropped == list(range(9, 200, 10))


def test_accepts_a_lasting_change():
    rng = np.random.default_rng(0)
    tracker = CoherentResidual()
    for _ in range(20):
        tracker(_receive(_room(1), rng))
    results = [tracker(_receive(_room(2), rng)) for _ in range(RESYNC_AFTER + 5)]
    assert all(r is None for r in results[:RESYNC_AFTER])
    assert all(r is not None for r in results[RESYNC_AFTER:])


def test_dead_chain_does_not_break_the_residual():
    rng = np.random.default_rng(0)
    frame = _receive(_room(1), rng)
    frame[2] = 0
    tracker = CoherentResidual()
    for _ in range(3):
        assert np.isfinite(tracker(frame)).all()


def test_only_5g_uses_it():
    assert residual_for(load("24g")) is sanitize
    assert isinstance(residual_for(load("5g")), CoherentResidual)
