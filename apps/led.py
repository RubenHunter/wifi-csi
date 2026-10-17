"""Toggle an RX-router LED when motion crosses a calibrated threshold.

Calibrates for 15 s. Threshold is mean + 3 standard deviations of the
motion index. Startup lists sysfs LEDs over one SSH and picks a name.
One SSH command per later toggle. Nothing here opens SSH at import.
"""
import argparse
import subprocess
import sys
import time
from collections import deque

import numpy as np

from csi.bands import load
from csi.motion import index
from csi.phase import sanitize
from csi.rx import client_stream
from csi.sim import Stream

CALIB_S = 15.0
WIN = 1000
SAMPLE_S = 0.05


def _ssh(router, remote, capture=False):
    try:
        return subprocess.run(
            [
                "ssh", "-o", "BatchMode=yes", "-o", "HostKeyAlgorithms=+ssh-rsa",
                "-o", "ConnectTimeout=5",
                "-o", "StrictHostKeyChecking=accept-new",
                f"root@{router}", remote,
            ],
            check=False,
            timeout=8,
            capture_output=capture,
            text=capture,
        )
    except subprocess.TimeoutExpired:
        return None


def pick_led(names):
    for name in names:
        if "wlan" in name:
            return name
    for name in names:
        if "green" in name:
            return name
    return names[0]


def find_led(router):
    result = _ssh(router, "ls /sys/class/leds", capture=True)
    names = [] if result is None or result.returncode != 0 else result.stdout.split()
    if not names:
        print(f"[-] ssh root@{router} failed", flush=True)
        sys.exit(1)
    return pick_led(names)


def set_led(router, on, led):
    val = "1" if on else "0"
    remote = (
        f"echo none > /sys/class/leds/{led}/trigger 2>/dev/null; "
        f"echo {val} > /sys/class/leds/{led}/brightness"
    )
    result = _ssh(router, remote)
    if result is None or result.returncode != 0:
        print(f"[-] ssh root@{router} failed", flush=True)


def _parser():
    p = argparse.ArgumentParser(prog="apps.led")
    p.add_argument("--band", default="24g")
    p.add_argument("--sim", action="store_true")
    p.add_argument("--relay-host", default="127.0.0.1")
    p.add_argument("--relay-port", type=int, default=8095)
    p.add_argument("--router", default=None)
    return p


def _records(args, band):
    if args.sim:
        return Stream(
            nr=band["nr"], nc=band["nc"], nt=band["tones"],
            channel=band["channel"]).gen()
    return client_stream(args.relay_host, args.relay_port)


def main(argv=None):
    args = _parser().parse_args(argv)
    band = load(args.band)
    router = band["lab"]["rx_lan"] if args.router is None else args.router
    led = find_led(router)
    buf = deque(maxlen=WIN)
    samples = []
    shape = None
    t0 = time.monotonic()
    threshold = None
    led_on = None
    next_sample = 0.0
    for rec in _records(args, band):
        csi = np.asarray(rec["csi"])
        if shape != csi.shape:
            buf.clear()
            shape = csi.shape
            if threshold is None:
                samples.clear()
                t0 = time.monotonic()
        buf.append(sanitize(csi))
        now = time.monotonic()
        if now < next_sample:
            continue
        next_sample = now + SAMPLE_S
        motion = float(index(np.asarray(buf)))
        if threshold is None:
            samples.append(motion)
            if now - t0 < CALIB_S or len(samples) < 2:
                continue
            arr = np.asarray(samples, dtype=np.float64)
            threshold = float(arr.mean() + 3.0 * arr.std())
            print(f"[*] led threshold {threshold:.6f} router {router}", flush=True)
        want = motion > threshold
        if want != led_on:
            set_led(router, want, led)
            led_on = want


if __name__ == "__main__":
    main()
