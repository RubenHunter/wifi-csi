"""Tee one router CSI stream to local downstream sockets."""
import argparse
import os
import socket
import struct
import threading
import time

from csi.rx import read_exact

IDLE_S = 5
MAX_LEN = 4096
STATUS_EVERY = 50
STATUS_PATH = os.path.expanduser("~/.config/csi-wifi/hub.status")


class LockedSet:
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
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    text = f"frames={stats['frames']} last={stats['last']}\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def forward(conn, downstreams, stats, status_path=None):
    conn.settimeout(IDLE_S)
    n_bad = 0
    while True:
        try:
            hdr = read_exact(conn, 2)
        except OSError:
            return
        if hdr is None:
            return
        (blen,) = struct.unpack(">H", hdr)
        if blen == 0 or blen > MAX_LEN:
            n_bad += 1
            if n_bad >= 4:
                return
            continue
        n_bad = 0
        try:
            frame = read_exact(conn, blen)
        except OSError:
            return
        if frame is None:
            return
        blob = hdr + frame
        dead = []
        for ds in downstreams:
            try:
                ds.sendall(blob)
            except OSError:
                dead.append(ds)
        for ds in dead:
            downstreams.discard(ds)
            try:
                ds.close()
            except OSError:
                pass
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


def serve(listen, downstream, status_path):
    downs = LockedSet()
    tee = _bind(downstream)
    router = _bind(listen)

    def accept_down():
        while True:
            conn, _addr = tee.accept()
            downs.add(conn)

    threading.Thread(target=accept_down, daemon=True).start()
    stats = {"frames": 0, "bytes": 0, "last": 0.0}
    while True:
        conn, _addr = router.accept()
        try:
            forward(conn, downs, stats, status_path=status_path)
        finally:
            try:
                write_status(status_path, stats)
            finally:
                conn.close()


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--listen", type=int, default=8090)
    p.add_argument("--downstream-port", type=int, default=8095)
    args = p.parse_args(argv)
    serve(args.listen, args.downstream_port, STATUS_PATH)


if __name__ == "__main__":
    main()
