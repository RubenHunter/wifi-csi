"""Tee one router CSI stream to local downstream sockets."""
import argparse
import socket
import threading
import time
from pathlib import Path

from csi.rx import CorruptStreamError, read_reports

IDLE_S = 5
STATUS_EVERY = 50
STATUS_PATH = Path.home() / ".config" / "csi-wifi" / "hub.status"


class LockedSet:
    """A set that is safe to change while another thread iterates it."""

    def __init__(self):
        self._items = set()
        self._lock = threading.Lock()

    def add(self, item):
        with self._lock:
            self._items.add(item)

    def discard(self, item):
        with self._lock:
            self._items.discard(item)

    def __iter__(self):
        with self._lock:
            items = list(self._items)
        return iter(items)


def write_status(path, stats):
    """Replace the status file atomically, so a reader never sees half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(f"frames={stats['frames']} last={stats['last']}\n", encoding="utf-8")
    tmp.replace(path)


def _reports(conn):
    """Reports until the router closes, stalls, errors, or sends garbage."""
    try:
        yield from read_reports(conn)
    except (OSError, CorruptStreamError):
        return


def _send_all(downstreams, blob):
    """Send blob to every downstream. Drop the ones that fail."""
    for conn in downstreams:
        try:
            conn.sendall(blob)
        except OSError:
            downstreams.discard(conn)
            conn.close()


def forward(conn, downstreams, stats, status_path=None):
    """Copy every report from conn to the downstreams until conn ends."""
    conn.settimeout(IDLE_S)
    for report in _reports(conn):
        blob = len(report).to_bytes(2, "big") + report
        _send_all(downstreams, blob)
        stats["frames"] += 1
        stats["bytes"] += len(blob)
        stats["last"] = time.time()
        if status_path and stats["frames"] % STATUS_EVERY == 0:
            write_status(status_path, stats)


def _bind(port):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(5)
    return srv


def _accept_into(tee, downstreams):
    while True:
        conn, _addr = tee.accept()
        downstreams.add(conn)


def serve(listen, downstream, status_path):
    """Accept one router at a time and tee it. Never returns."""
    downstreams = LockedSet()
    tee = _bind(downstream)
    router = _bind(listen)
    threading.Thread(target=_accept_into, args=(tee, downstreams), daemon=True).start()
    stats = {"frames": 0, "bytes": 0, "last": 0.0}
    while True:
        conn, _addr = router.accept()
        with conn:
            try:
                forward(conn, downstreams, stats, status_path=status_path)
            finally:
                write_status(status_path, stats)


def main(argv=None):
    p = argparse.ArgumentParser(prog="csi.hub")
    p.add_argument("--listen", type=int, default=8090)
    p.add_argument("--downstream-port", type=int, default=8095)
    args = p.parse_args(argv)
    serve(args.listen, args.downstream_port, STATUS_PATH)


if __name__ == "__main__":
    main()
