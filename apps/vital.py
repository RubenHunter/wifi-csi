"""Presence and a breath trace from one phase series.

Each frame is one scalar, not per-tone. The scalar is the mean, across
links, of unwrapped phase before mean removal, because the sanitized
residual mean is ~0. BPM was not validated on a live person.
"""
import time
from collections import deque

import numpy as np

from apps import common
from csi.bands import load
from csi.coherent import residual_for
from csi.motion import index

HTTP_PORT = 8084
WS_PORT = 8085
WIN = 1000
SCALAR_WIN = 24000
WAVE_MAX = 96
WAVE_DT = 0.25
PUB_S = 0.1
BREATH_LO = 0.1
BREATH_HI = 0.5
BREATH_MIN_SAMPLES = 16
BREATH_MIN_S = 2.0
BREATH_MIN_FS = 2.0


def frame_scalar(csi):
    """Mean unwrapped phase of one frame, averaged over links."""
    phase = np.unwrap(np.angle(csi), axis=-1)
    return float(phase.mean(axis=-1).mean())


def _breath(scalars, times):
    """Breaths per minute, share of band power at the peak, sample rate."""
    fs = common.rate(times)
    n = len(scalars)
    if n < BREATH_MIN_SAMPLES or fs < BREATH_MIN_FS or times[-1] - times[0] < BREATH_MIN_S:
        return 0.0, 0.0, fs
    x = np.asarray(scalars, dtype=np.float64)
    x -= x.mean()
    power = np.abs(np.fft.rfft(x * np.hanning(n))) ** 2
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    power[(freqs < BREATH_LO) | (freqs > BREATH_HI)] = 0.0
    total = float(power.sum())
    if total <= 0.0:
        return 0.0, 0.0, fs
    peak = int(np.argmax(power))
    return float(freqs[peak] * 60.0), float(power[peak] / total), fs


def ingest(records, band, host, mode):
    window = deque(maxlen=WIN)
    scalars = deque(maxlen=SCALAR_WIN)
    times = deque(maxlen=SCALAR_WIN)
    wave = deque(maxlen=WAVE_MAX)
    shape = None
    next_pub = 0.0
    next_wave = 0.0
    residual_of = residual_for(band)
    for rec in records:
        csi = rec["csi"]
        if shape != csi.shape:
            for series in (window, scalars, times, wave):
                series.clear()
            shape = csi.shape
        host.note_frame()
        residual = residual_of(csi)
        if residual is None:
            continue
        window.append(residual)
        scalars.append(frame_scalar(csi))
        now = time.monotonic()
        times.append(now)
        if now >= next_wave:
            wave.append(scalars[-1])
            next_wave = now + WAVE_DT
        if now < next_pub:
            continue
        next_pub = now + PUB_S
        motion = index(np.asarray(window))
        bpm, conf, fs = _breath(scalars, times)
        host.publish({
            "presence": motion > band["vital"]["presence"],
            "bpm": bpm,
            "breath_conf": conf,
            "motion": motion,
            "wave": list(wave),
            "fs": fs,
            "mode": mode,
        })


def main(argv=None):
    args = common.build_parser("apps.vital").parse_args(argv)
    band = load(args.band)
    host = common.start_host("vital", HTTP_PORT, WS_PORT, band)
    ingest(common.records(args, band), band, host, common.mode(args))


if __name__ == "__main__":
    main()
