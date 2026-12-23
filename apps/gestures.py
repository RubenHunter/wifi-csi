"""Gesture demo. Published state is only still, wave, or bend."""
import threading
import time
from collections import deque

from apps import common
from csi.bands import load
from csi.coherent import residual_for
from csi.gesture import GestureEngine

HTTP_PORT = 8082
WS_PORT = 8083
TICK_S = 0.1
LABELS = ("still", "wave", "bend")
ZONE_COMMANDS = {f"zone {name}": name for name in ("LEFT", "CENTER", "RIGHT")}


def _label(state):
    """The page has no calibrating or warming-up state. Both show as still."""
    label = state["class_"] if state else "still"
    return label if label in LABELS else "still"


def _message_handler(engine, lock):
    def on_message(message):
        if isinstance(message, bytes):
            message = message.decode("utf-8", "replace")
        command = message.strip()
        with lock:
            if command == "calibrate":
                engine.start_calibration()
            elif command in ZONE_COMMANDS:
                engine.start_zone_cal(ZONE_COMMANDS[command])
    return on_message


def ingest(records, band, host, engine, lock, mode):
    times = deque(maxlen=1000)
    events = deque(maxlen=8)
    next_tick = 0.0
    n_events = 0
    for rec in records:
        now = time.monotonic()
        times.append(now)
        host.note_frame()
        with lock:
            engine.add(rec["csi"])
            if now < next_tick:
                continue
            next_tick = now + TICK_S
            state, event = engine.tick()
        if event:
            n_events += 1
            events.append(dict(event, n=n_events))
        host.publish({
            "state": _label(state),
            "events": list(events),
            "fps": common.rate(times),
            "mode": mode,
            "experimental": band["experimental"],
        })


def main(argv=None):
    args = common.build_parser("apps.gestures").parse_args(argv)
    band = load(args.band)
    engine = GestureEngine(
        thr=band["gesture"], enable_zone=band["zone"], enable_aoa=band["aoa"],
        residual=residual_for(band), decimate=band["decimate"])
    lock = threading.Lock()
    host = common.start_host(
        "gestures", HTTP_PORT, WS_PORT, band,
        on_message=_message_handler(engine, lock))
    ingest(common.records(args, band), band, host, engine, lock, common.mode(args))


if __name__ == "__main__":
    main()
