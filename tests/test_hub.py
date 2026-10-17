import socket, threading
from csi.hub import forward, LockedSet

def test_forward_reaches_downstream():
    a, b = socket.socketpair()
    downs = LockedSet()
    c, d = socket.socketpair()
    downs.add(c)
    payload = b"\x00\x04" + b"abcd"
    threading.Thread(target=forward, args=(a, downs, {"frames": 0, "bytes": 0}), daemon=True).start()
    b.sendall(payload)
    got = d.recv(6)
    assert got == payload
    b.close()
