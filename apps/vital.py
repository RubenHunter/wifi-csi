"""Presence and a breath trace from one phase series.

Each frame is one scalar, not per-tone. The scalar is the mean, across
links, of unwrapped phase before mean removal, because the sanitized
residual mean is ~0. BPM was not validated on a live person.
"""
import argparse
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from csi.bands import load
from csi.motion import index
from csi.phase import sanitize
from csi.rx import client_stream
from csi.sim import Stream
from csi.web import Host

ROOT = Path(__file__).resolve().parents[1]
HTTP_PORT = 8084
WS_PORT = 8085
WIN = 1000
SCALAR_WIN = 24000
WAVE_MAX = 96
WAVE_DT = 0.25
PUB_S = 0.1
BREATH_LO = 0.1
BREATH_HI = 0.5
PRESENCE = 0.12


def frame_scalar(csi):
    ph = np.angle(np.asarray(csi))
    nr, nc, _nt = ph.shape
    acc = 0.0
    for r in range(nr):
        for c in range(nc):
            acc += float(np.unwrap(ph[r, c]).mean())
    return acc / (nr * nc)


def _parser():
    p = argparse.ArgumentParser(prog="apps.vital")
    p.add_argument("--band", default="24g")
    p.add_argument("--sim", action="store_true")
    p.add_argument("--relay-host", default="127.0.0.1")
    p.add_argument("--relay-port", type=int, default=8095)
    return p


def _records(args, band):
    if args.sim:
        return Stream(
            nr=band["nr"], nc=band["nc"], nt=band["tones"],
            channel=band["channel"]).gen()
    return client_stream(args.relay_host, args.relay_port)


def _breath(scalars, times):
    n = len(scalars)
    if n < 2 or len(times) < 2:
        return 0.0, 0.0, 0.0
    dt = times[-1] - times[0]
    if dt <= 0:
        return 0.0, 0.0, 0.0
    fs = (n - 1) / dt
    if n < 16 or dt < 2.0 or fs < 2.0:
        return 0.0, 0.0, float(fs)
    x = np.asarray(scalars, dtype=np.float64)
    x = x - x.mean()
    spec = np.abs(np.fft.rfft(x * np.hanning(n))) ** 2
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    band = (freqs >= BREATH_LO) & (freqs <= BREATH_HI)
    power = float(spec[band].sum())
    if power <= 0.0:
        return 0.0, 0.0, float(fs)
    masked = spec.copy()
    masked[~band] = 0.0
    pk = int(np.argmax(masked))
    bpm = float(freqs[pk] * 60.0)
    conf = float(spec[pk] / power)
    return bpm, conf, float(fs)


def ingest(args, band, host, mode):
    phase = deque(maxlen=WIN)
    scalars = deque(maxlen=SCALAR_WIN)
    times = deque(maxlen=SCALAR_WIN)
    wave = deque(maxlen=WAVE_MAX)
    shape = None
    next_pub = 0.0
    next_wave = 0.0
    for rec in _records(args, band):
        csi = np.asarray(rec["csi"])
        if shape != csi.shape:
            phase.clear()
            scalars.clear()
            times.clear()
            wave.clear()
            shape = csi.shape
        ph = sanitize(csi)
        now = time.monotonic()
        phase.append(ph)
        scalars.append(frame_scalar(csi))
        times.append(now)
        host.note_frame()
        if now >= next_wave:
            wave.append(scalars[-1])
            next_wave = now + WAVE_DT
        if now < next_pub:
            continue
        next_pub = now + PUB_S
        motion = float(index(np.asarray(phase)))
        bpm, conf, fs = _breath(scalars, times)
        host.publish({
            "presence": motion > PRESENCE,
            "bpm": bpm,
            "breath_conf": conf,
            "motion": motion,
            "wave": [float(v) for v in wave],
            "fs": fs,
            "mode": mode,
        })


def main(argv=None):
    args = _parser().parse_args(argv)
    band = load(args.band)
    mode = "sim" if args.sim else "live"
    host = Host(
        ROOT / "web" / "vital", HTTP_PORT, WS_PORT, args.band,
        bool(band["experimental"]), ROOT / "web" / "shared.css")
    threading.Thread(target=host.start, daemon=True).start()
    host.wait_ready(5)
    ingest(args, band, host, mode)


if __name__ == "__main__":
    main()
