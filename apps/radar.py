"""Motion radar. Link labels follow ravel order r * nc + c."""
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
HTTP_PORT = 8080
WS_PORT = 8081
WIN = 1000
PUB_S = 0.1


def link_bars(values, nr, nc):
    labels = [f"TX{c}→RX{r}" for r in range(nr) for c in range(nc)]
    return [
        {"label": label, "value": float(value)}
        for label, value in zip(labels, values)
    ]


def _parser():
    p = argparse.ArgumentParser(prog="apps.radar")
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


def _fps(times):
    if len(times) < 2:
        return 0.0
    dt = times[-1] - times[0]
    if dt <= 0:
        return 0.0
    return (len(times) - 1) / dt


def _stats(win, nr, nc, nt):
    n = win.shape[0]
    if n < 2:
        return [0.0] * (nr * nc), [0.0] * nt
    arr = win.reshape(n, nr * nc, nt)
    values = np.abs(np.diff(arr, axis=0)).mean(axis=(0, 2))
    subvar = arr.var(axis=0).mean(axis=0)
    return values, subvar


def ingest(args, band, host, mode):
    buf = deque(maxlen=WIN)
    times = deque(maxlen=WIN)
    shape = None
    nr = nc = nt = 0
    next_pub = 0.0
    radar = band["radar"]
    thresholds = {
        "state_low": float(radar["state_low"]),
        "state_high": float(radar["state_high"]),
        "event_thr": float(radar["event_thr"]),
    }
    for rec in _records(args, band):
        csi = np.asarray(rec["csi"])
        if shape != csi.shape:
            buf.clear()
            shape = csi.shape
            nr, nc, nt = shape
        buf.append(sanitize(csi))
        now = time.monotonic()
        times.append(now)
        host.note_frame()
        if now < next_pub:
            continue
        next_pub = now + PUB_S
        win = np.asarray(buf)
        values, subvar = _stats(win, nr, nc, nt)
        host.publish({
            "motion": float(index(win)),
            "links": link_bars(values, nr, nc),
            "subvar": [float(x) for x in np.asarray(subvar).ravel()],
            "fps": float(_fps(times)),
            "rssi": int(rec["rssi"]),
            "ch": int(rec["channel"]),
            "mode": mode,
            "stale": False,
            "thresholds": thresholds,
        })


def main(argv=None):
    args = _parser().parse_args(argv)
    band = load(args.band)
    mode = "sim" if args.sim else "live"
    host = Host(
        ROOT / "web" / "radar", HTTP_PORT, WS_PORT, args.band,
        bool(band["experimental"]), ROOT / "web" / "shared.css")
    threading.Thread(target=host.start, daemon=True).start()
    host.wait_ready(5)
    ingest(args, band, host, mode)


if __name__ == "__main__":
    main()
