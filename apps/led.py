"""Toggle an RX-router LED when motion crosses a calibrated threshold.

Calibrates for 15 s. Threshold is mean + 3 standard deviations of the
motion index. Startup lists sysfs LEDs over one SSH and picks a name.
One SSH command per later toggle. Nothing here opens SSH at import.
"""
import subprocess
import sys
import time
from collections import deque

import numpy as np

from apps import common
from csi import ssh
from csi.bands import load
from csi.coherent import residual_for
from csi.motion import index

CALIB_S = 15.0
WIN = 1000
SAMPLE_S = 0.05
SSH_TIMEOUT_S = 8


def _ssh(router, remote):
    """Output of remote, or None if it failed or timed out."""
    try:
        result = ssh.run(router, remote, timeout=SSH_TIMEOUT_S,
                         stdout=subprocess.PIPE, text=True)
    except subprocess.TimeoutExpired:
        result = None
    if result is None or result.returncode != 0:
        print(f"[-] ssh root@{router} failed", flush=True)
        return None
    return result.stdout


def pick_led(names):
    """Prefer a wlan LED, then a green one, then whatever is first."""
    for wanted in ("wlan", "green"):
        for name in names:
            if wanted in name:
                return name
    return names[0]


def find_led(router):
    names = (_ssh(router, "ls /sys/class/leds") or "").split()
    if not names:
        sys.exit(f"[-] no LED found on {router}")
    return pick_led(names)


def set_led(router, on, led):
    _ssh(router,
         f"echo none > /sys/class/leds/{led}/trigger 2>/dev/null; "
         f"echo {int(on)} > /sys/class/leds/{led}/brightness")


def motion_samples(records, residual_of):
    """Yield (time, motion, shape_changed) every SAMPLE_S."""
    window = deque(maxlen=WIN)
    shape = None
    changed = False
    next_sample = 0.0
    for rec in records:
        csi = rec["csi"]
        if shape != csi.shape:
            window.clear()
            shape = csi.shape
            changed = True
        residual = residual_of(csi)
        if residual is None:
            continue
        window.append(residual)
        now = time.monotonic()
        if now < next_sample:
            continue
        next_sample = now + SAMPLE_S
        yield now, index(np.asarray(window)), changed
        changed = False


def run(records, residual_of, router, led):
    calibration = []
    started = 0.0
    threshold = None
    led_on = None
    for now, motion, shape_changed in motion_samples(records, residual_of):
        if threshold is None:
            if shape_changed:
                calibration.clear()
                started = now
            calibration.append(motion)
            if now - started < CALIB_S or len(calibration) < 2:
                continue
            threshold = float(np.mean(calibration) + 3.0 * np.std(calibration))
            print(f"[*] led threshold {threshold:.6f} router {router}", flush=True)
        want = motion > threshold
        if want != led_on:
            set_led(router, want, led)
            led_on = want


def main(argv=None):
    parser = common.build_parser("apps.led")
    parser.add_argument("--router", default=None)
    args = parser.parse_args(argv)
    band = load(args.band)
    router = args.router or band["lab"]["rx_lan"]
    run(common.records(args, band), residual_for(band), router, find_led(router))


if __name__ == "__main__":
    main()
