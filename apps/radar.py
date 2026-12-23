"""Motion radar. Link labels follow ravel order r * nc + c."""
import time
from collections import deque

import numpy as np

from apps import common
from csi.bands import load
from csi.coherent import residual_for
from csi.motion import index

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


def _stats(window, shape):
    """Frame-to-frame change per link, and variance per tone."""
    nr, nc, nt = shape
    if len(window) < 2:
        return np.zeros(nr * nc), np.zeros(nt)
    links = window.reshape(-1, nr * nc, nt)
    per_link = np.abs(np.diff(links, axis=0)).mean(axis=(0, 2))
    per_tone = links.var(axis=0).mean(axis=0)
    return per_link, per_tone


def ingest(records, band, host, mode):
    window = deque(maxlen=WIN)
    times = deque(maxlen=WIN)
    shape = None
    next_pub = 0.0
    residual_of = residual_for(band)
    for rec in records:
        csi = rec["csi"]
        if shape != csi.shape:
            window.clear()
            shape = csi.shape
        residual = residual_of(csi)
        now = time.monotonic()
        times.append(now)
        host.note_frame()
        if residual is None:
            continue
        window.append(residual)
        if now < next_pub:
            continue
        next_pub = now + PUB_S
        residuals = np.asarray(window)
        per_link, per_tone = _stats(residuals, shape)
        host.publish({
            "motion": index(residuals),
            "links": link_bars(per_link, *shape[:2]),
            "subvar": per_tone.tolist(),
            "fps": common.rate(times),
            "rssi": rec["rssi"],
            "ch": rec["channel"],
            "mode": mode,
            "stale": False,
            "thresholds": band["radar"],
        })


def main(argv=None):
    args = common.build_parser("apps.radar").parse_args(argv)
    band = load(args.band)
    host = common.start_host("radar", HTTP_PORT, WS_PORT, band)
    ingest(common.records(args, band), band, host, common.mode(args))


if __name__ == "__main__":
    main()
