"""Gesture demo. Published state is only still, wave, or bend."""
import argparse
import threading
import time
from collections import deque
from pathlib import Path

from csi.bands import load
from csi.gesture import GestureEngine
from csi.rx import client_stream
from csi.sim import Stream
from csi.web import Host

ROOT = Path(__file__).resolve().parents[1]
HTTP_PORT = 8082
WS_PORT = 8083
TICK_S = 0.1
LABELS = ("still", "wave", "bend")


def _parser():
    p = argparse.ArgumentParser(prog="apps.gestures")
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


def _text(message):
    if isinstance(message, bytes):
        message = message.decode("utf-8", "replace")
    return str(message).strip()


def _label(state):
    if not state:
        return "still"
    label = state.get("class_", "still")
    if label not in LABELS:
        return "still"
    return label


def ingest(args, band, host, engine, lock, mode):
    times = deque(maxlen=1000)
    events = deque(maxlen=8)
    next_tick = 0.0
    n_ev = 0
    experimental = bool(band["experimental"])
    for rec in _records(args, band):
        now = time.monotonic()
        times.append(now)
        host.note_frame()
        with lock:
            engine.add(rec["csi"])
            if now < next_tick:
                continue
            next_tick = now + TICK_S
            state, ev = engine.tick()
            if ev and ev.get("gesture") in LABELS:
                n_ev += 1
                events.append({
                    "gesture": ev["gesture"],
                    "conf": float(ev.get("conf", 0.0)),
                    "n": n_ev,
                })
            host.publish({
                "state": _label(state),
                "events": list(events),
                "fps": float(_fps(times)),
                "mode": mode,
                "experimental": experimental,
            })


def main(argv=None):
    args = _parser().parse_args(argv)
    band = load(args.band)
    mode = "sim" if args.sim else "live"
    engine = GestureEngine(thr=band["gesture"], enable_zone=band["zone"])
    lock = threading.Lock()

    def on_message(message):
        text = _text(message)
        with lock:
            if text == "calibrate":
                engine.start_calibration()
            elif text in ("zone LEFT", "zone CENTER", "zone RIGHT"):
                engine.start_zone_cal(text.split()[1])

    host = Host(
        ROOT / "web" / "gestures", HTTP_PORT, WS_PORT, args.band,
        bool(band["experimental"]), ROOT / "web" / "shared.css",
        on_message=on_message, zone=bool(band["zone"]))
    threading.Thread(target=host.start, daemon=True).start()
    host.wait_ready(5)
    ingest(args, band, host, engine, lock, mode)


if __name__ == "__main__":
    main()
