"""Replay recorded captures through the gesture engine. No radios needed.

    python -m apps.replay --band 5g --idle still.npz still2.npz wave.npz

Each file is an npz with csi (frames, nr, nc, tones) and wall (seconds). The
engine calibrates on --idle, then prints one line per file: the share of
ticks per label, the gestures fired, and the motion range that the radar
cuts are compared with.
"""
import argparse
from collections import Counter, deque
from pathlib import Path

import numpy as np

from csi.bands import DEFAULT_BAND, load
from csi.coherent import residual_for
from csi.gesture import GestureEngine
from csi.motion import index

TICK_S = 0.1
CALIB_S = 4.0
MOTION_WIN = 1000


def _load(path):
    with np.load(path) as capture:
        return capture["csi"], capture["wall"] - capture["wall"][0]


def _run(engine, csi, times):
    """Yield (state, event) once per TICK_S of recorded time."""
    engine.res.clear()
    engine.times.clear()
    next_tick = 0.0
    for frame, t in zip(csi, times):
        engine.add(frame, t)
        if t >= next_tick:
            next_tick = t + TICK_S
            yield engine.tick()


def _motion(band, csi):
    """Median and maximum motion index, as the radar computes it."""
    residual_of = residual_for(band)
    window = deque(maxlen=MOTION_WIN)
    values = []
    for i, frame in enumerate(csi):
        residual = residual_of(frame)
        if residual is not None:
            window.append(residual)
        if i % 100 == 0 and len(window) == MOTION_WIN:
            values.append(index(window))
    return (np.median(values), max(values)) if values else (0.0, 0.0)


def replay(band, idle, path):
    """Label counts and event counts for path, calibrated on idle."""
    engine = GestureEngine(
        thr=band["gesture"], calib_s=CALIB_S, enable_aoa=False,
        residual=residual_for(band), decimate=band["decimate"])
    for _ in _run(engine, *_load(idle)):
        pass
    if engine.calibrating:
        raise SystemExit(f"{idle} is too short or too noisy to calibrate on")
    labels, events = Counter(), Counter()
    for state, event in _run(engine, *_load(path)):
        if state:
            labels[state["class_"]] += 1
        if event and event["gesture"] != "still":
            events[event["gesture"]] += 1
    return labels, events


def main(argv=None):
    p = argparse.ArgumentParser(prog="apps.replay")
    p.add_argument("--band", default=DEFAULT_BAND)
    p.add_argument("--idle", type=Path, required=True, help="capture of a still room")
    p.add_argument("captures", type=Path, nargs="+")
    args = p.parse_args(argv)
    band = load(args.band)
    for path in args.captures:
        labels, events = replay(band, args.idle, path)
        median, peak = _motion(band, _load(path)[0])
        total = max(1, sum(labels.values()))
        share = " ".join(f"{k}={n / total:.0%}" for k, n in labels.most_common())
        print(f"{path.stem:15s} {share:32s} events={dict(events)} "
              f"motion={median:.3f} max={peak:.3f}")


if __name__ == "__main__":
    main()
