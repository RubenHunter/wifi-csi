"""Parse Atheros CSI frames from the router TCP stream."""
import socket
import struct
import time

import numpy as np


def unpack_csi(raw, nc, nr, num_tones):
    """Unpack 10-bit I/Q per (subcarrier, tx, rx), LSB-first.

    imag then real, sign-extended 10-bit two's complement.
    """
    bits = int.from_bytes(raw, "little")
    csi = np.zeros((nr, nc, num_tones), dtype=np.complex64)
    pos = 0
    for k in range(num_tones):
        for c in range(nc):
            for r in range(nr):
                imag = (bits >> pos) & 0x3FF
                pos += 10
                real = (bits >> pos) & 0x3FF
                pos += 10
                if imag >= 512:
                    imag -= 1024
                if real >= 512:
                    real -= 1024
                csi[r, c, k] = complex(real, imag)
    return csi


def parse_frame(buf, want=None):
    """Parse one kernel report. Returns dict or None.

    want: optional (channel, nr, nc, num_tones). Mismatch returns before
    the 10-bit CSI unpack.
    """
    if len(buf) < 27:
        return None
    tstamp = int.from_bytes(buf[0:8], "big")
    csi_len = int.from_bytes(buf[8:10], "big")
    channel = int.from_bytes(buf[10:12], "big")
    phyerr, noise, rate, chanbw = buf[12], buf[13], buf[14], buf[15]
    num_tones, nr, nc = buf[16], buf[17], buf[18]
    if want is not None and (channel, nr, nc, num_tones) != want:
        return None
    rssi, rssi0, rssi1, rssi2 = buf[19], buf[20], buf[21], buf[22]
    if csi_len == 0 or nr == 0 or nc == 0 or num_tones == 0:
        return None
    if len(buf) < 25 + csi_len:
        return None
    raw = buf[25:25 + csi_len]
    csi = unpack_csi(raw, nc, nr, num_tones)
    return dict(
        tstamp=tstamp, channel=channel, rate=rate, chanbw=chanbw,
        num_tones=num_tones, nr=nr, nc=nc,
        rssi=rssi, rssi0=rssi0, rssi1=rssi1, rssi2=rssi2,
        noise=noise, phyerr=phyerr, csi=csi,
        payload=buf[25 + csi_len:],
    )


def read_exact(conn, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def shape_lock(records, warmup=300):
    """Yield only records matching the dominant (channel, nr, nc, tones)."""
    from collections import Counter
    c = Counter()
    buf = []
    for rec in records:
        buf.append(rec)
        c[(rec["channel"], rec["nr"], rec["nc"], rec["num_tones"])] += 1
        if len(buf) >= warmup:
            break
    if not buf:
        return
    key = c.most_common(1)[0][0]
    print(f"[*] shape lock: ch {key[0]} {key[1]}x{key[2]} {key[3]} tones "
          f"({c[key]}/{len(buf)} warmup frames)", flush=True)

    def ok(rec):
        return (rec["channel"], rec["nr"], rec["nc"], rec["num_tones"]) == key

    for rec in buf:
        if ok(rec):
            yield rec
    for rec in records:
        if ok(rec):
            yield rec


def sock_records(conn, idle_timeout, label):
    """Parse length-prefixed recvCSI records off a connected socket."""
    n_bad = 0
    while True:
        try:
            hdr = read_exact(conn, 2)
        except socket.timeout:
            print(f"[-] {label} idle {idle_timeout}s, dropping")
            return
        if hdr is None:
            return
        (blen,) = struct.unpack(">H", hdr)
        if blen == 0 or blen > 4096:
            n_bad += 1
            if n_bad >= 4:
                print(f"[!] {label}: too many corrupt lengths, dropping")
                return
            continue
        n_bad = 0
        try:
            frame = read_exact(conn, blen)
        except socket.timeout:
            print(f"[-] {label} idle {idle_timeout}s, dropping")
            return
        if frame is None:
            return
        rec = parse_frame(frame)
        if rec is not None:
            yield rec


def stream_records(port=8090, idle_timeout=None, lock=True):
    """Yield parsed records; blocks waiting for router connections."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(1)
    print(f"[+] listening on TCP :{port} (start router side now)")
    while True:
        conn, addr = srv.accept()
        try:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        if idle_timeout:
            conn.settimeout(idle_timeout)
        print(f"[+] router connected: {addr[0]}")
        with conn:
            recs = sock_records(conn, idle_timeout, addr[0])
            if lock:
                recs = shape_lock(recs)
            yield from recs
        print("[-] router disconnected; waiting for reconnect...")


def client_stream(host, port, idle_timeout=None, lock=True):
    """Yield parsed records from a hub/relay. Reconnects forever."""
    while True:
        try:
            s = socket.create_connection((host, port), timeout=10)
        except OSError:
            print(f"[-] relay {host}:{port} not up, retrying in 2s...")
            time.sleep(2)
            continue
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        if idle_timeout:
            s.settimeout(idle_timeout)
        print(f"[+] connected to relay {host}:{port}")
        with s:
            recs = sock_records(s, idle_timeout, f"relay {host}:{port}")
            if lock:
                recs = shape_lock(recs)
            yield from recs
        print("[-] relay closed; reconnecting...")
        time.sleep(1)


def frame_to_bytes(rec):
    """Rebuild the raw kernel buffer from a parsed record."""
    csi = rec["csi"]
    nr, nc, nt = csi.shape
    bits, pos = 0, 0
    for k in range(nt):
        for c in range(nc):
            for r in range(nr):
                z = csi[r, c, k]
                imag = int(z.imag) & 0x3FF
                real = int(z.real) & 0x3FF
                bits |= imag << pos
                pos += 10
                bits |= real << pos
                pos += 10
    csi_len = (pos + 7) // 8
    raw = bits.to_bytes(csi_len, "little")
    p = rec["payload"]
    buf = bytearray()
    buf += rec["tstamp"].to_bytes(8, "big")
    buf += csi_len.to_bytes(2, "big")
    buf += rec["channel"].to_bytes(2, "big")
    buf += bytes([
        rec["phyerr"], rec["noise"], rec["rate"], rec["chanbw"],
        rec["num_tones"], rec["nr"], rec["nc"],
        rec["rssi"], rec["rssi0"], rec["rssi1"], rec["rssi2"],
    ])
    buf += len(p).to_bytes(2, "big")
    buf += raw + p
    return bytes(buf)
