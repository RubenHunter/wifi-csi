import socket
import threading

from csi.hub import LockedSet, forward


def test_forward_reaches_downstream():
    a, b = socket.socketpair()
    downs = LockedSet()
    c, d = socket.socketpair()
    downs.add(c)
    payload = b"\x00\x04" + b"abcd"
    stats = {"frames": 0, "bytes": 0}
    threading.Thread(target=forward, args=(a, downs, stats), daemon=True).start()
    b.sendall(payload)
    got = d.recv(6)
    assert got == payload
    b.close()


def test_forward_drops_a_closed_downstream():
    router, feed = socket.socketpair()
    dead, dead_peer = socket.socketpair()
    dead_peer.close()
    downs = LockedSet()
    downs.add(dead)
    feed.sendall(b"\x00\x04abcd" * 2)
    feed.close()
    stats = {"frames": 0, "bytes": 0}
    forward(router, downs, stats)
    assert list(downs) == []
    assert stats["frames"] == 2
