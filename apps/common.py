"""What every demo shares: arguments, the record source, and the web host."""
import argparse
import threading
from pathlib import Path

from csi.bands import DEFAULT_BAND
from csi.rx import client_stream
from csi.sim import Stream
from csi.web import Host

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
READY_TIMEOUT_S = 5


def build_parser(prog):
    p = argparse.ArgumentParser(prog=prog)
    p.add_argument("--band", default=DEFAULT_BAND)
    p.add_argument("--sim", action="store_true")
    p.add_argument("--relay-host", default="127.0.0.1")
    p.add_argument("--relay-port", type=int, default=8095)
    return p


def records(args, band):
    """Simulated records with --sim, otherwise records from the hub."""
    if args.sim:
        return Stream(nr=band["nr"], nc=band["nc"], nt=band["tones"],
                      channel=band["channel"]).gen()
    return client_stream(args.relay_host, args.relay_port)


def mode(args):
    return "sim" if args.sim else "live"


def rate(times):
    """Events per second over a window of monotonic timestamps."""
    if len(times) < 2:
        return 0.0
    dt = times[-1] - times[0]
    return (len(times) - 1) / dt if dt > 0 else 0.0


def start_host(page, http_port, ws_port, band, on_message=None):
    """Serve web/<page> on a daemon thread. Returns the ready Host."""
    host = Host(
        WEB_DIR / page, http_port, ws_port, band["name"],
        band["experimental"], shared_dir=WEB_DIR,
        on_message=on_message, zone=band["zone"])
    threading.Thread(target=host.start, daemon=True).start()
    host.wait_ready(READY_TIMEOUT_S)
    return host
