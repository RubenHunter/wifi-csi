"""Parse Atheros CSI frames from the router TCP stream.

Each record on the wire is a big-endian u16 length, then one kernel report:

    0   u64  timestamp            16  u8  tones
    8   u16  CSI length           17  u8  nr, receive chains
    10  u16  channel, MHz         18  u8  nc, transmit streams
    12  u8   PHY error            19  u8  RSSI, combined then per chain (4)
    13  u8   noise                23  u16 payload length
    14  u8   rate                 25  CSI, then payload
    15  u8   channel bandwidth
"""
import socket
import struct
import time
from collections import Counter

import numpy as np

HEADER = struct.Struct(">QHH11BH")
MIN_REPORT_LEN = 27
MAX_REPORT_LEN = 4096
MAX_BAD_LENGTHS = 4

IQ_BITS = 10
IQ_MASK = (1 << IQ_BITS) - 1
IQ_SIGN = 1 << (IQ_BITS - 1)

CONNECT_TIMEOUT_S = 10
RETRY_S = 2
RECONNECT_S = 1


class CorruptStreamError(Exception):
    """Too many illegal record lengths in a row."""


def _signed(value):
    """Sign-extend a 10-bit two's complement value."""
    return value - (1 << IQ_BITS) if value >= IQ_SIGN else value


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
                imag = _signed((bits >> pos) & IQ_MASK)
                real = _signed((bits >> (pos + IQ_BITS)) & IQ_MASK)
                pos += 2 * IQ_BITS
                csi[r, c, k] = complex(real, imag)
    return csi


def pack_csi(csi):
    """Inverse of unpack_csi."""
    nr, nc, num_tones = csi.shape
    bits = pos = 0
    for k in range(num_tones):
        for c in range(nc):
            for r in range(nr):
                z = csi[r, c, k]
                bits |= (int(z.imag) & IQ_MASK) << pos
                bits |= (int(z.real) & IQ_MASK) << (pos + IQ_BITS)
                pos += 2 * IQ_BITS
    return bits.to_bytes((pos + 7) // 8, "little")


def parse_frame(buf, want=None):
    """Parse one kernel report. Returns dict or None.

    want: optional (channel, nr, nc, num_tones). Mismatch returns before
    the 10-bit CSI unpack.
    """
    if len(buf) < MIN_REPORT_LEN:
        return None
    (tstamp, csi_len, channel, phyerr, noise, rate, chanbw, num_tones, nr, nc,
     rssi, rssi0, rssi1, rssi2, _payload_len) = HEADER.unpack_from(buf)
    if want is not None and (channel, nr, nc, num_tones) != want:
        return None
    if 0 in (csi_len, nr, nc, num_tones):
        return None
    csi_end = HEADER.size + csi_len
    if len(buf) < csi_end:
        return None
    return dict(
        tstamp=tstamp, channel=channel, rate=rate, chanbw=chanbw,
        num_tones=num_tones, nr=nr, nc=nc,
        rssi=rssi, rssi0=rssi0, rssi1=rssi1, rssi2=rssi2,
        noise=noise, phyerr=phyerr,
        csi=unpack_csi(buf[HEADER.size:csi_end], nc, nr, num_tones),
        payload=buf[csi_end:],
    )


def frame_to_bytes(rec):
    """Rebuild the raw kernel buffer from a parsed record."""
    raw = pack_csi(rec["csi"])
    payload = rec["payload"]
    header = HEADER.pack(
        rec["tstamp"], len(raw), rec["channel"],
        rec["phyerr"], rec["noise"], rec["rate"], rec["chanbw"],
        rec["num_tones"], rec["nr"], rec["nc"],
        rec["rssi"], rec["rssi0"], rec["rssi1"], rec["rssi2"],
        len(payload))
    return header + raw + payload


def read_exact(conn, n):
    """Read n bytes, or None if the peer closes first."""
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def read_reports(conn):
    """Yield raw reports off a socket until the peer closes.

    Raises CorruptStreamError after MAX_BAD_LENGTHS illegal lengths in a
    row. Socket errors and timeouts propagate.
    """
    n_bad = 0
    while True:
        header = read_exact(conn, 2)
        if header is None:
            return
        length = int.from_bytes(header, "big")
        if not 0 < length <= MAX_REPORT_LEN:
            n_bad += 1
            if n_bad >= MAX_BAD_LENGTHS:
                raise CorruptStreamError
            continue
        n_bad = 0
        report = read_exact(conn, length)
        if report is None:
            return
        yield report


def _shape_key(rec):
    return rec["channel"], rec["nr"], rec["nc"], rec["num_tones"]


def shape_lock(records, warmup=300):
    """Yield only records matching the dominant (channel, nr, nc, tones)."""
    head = []
    for rec in records:
        head.append(rec)
        if len(head) >= warmup:
            break
    if not head:
        return
    [(key, count)] = Counter(map(_shape_key, head)).most_common(1)
    channel, nr, nc, num_tones = key
    print(f"[*] shape lock: ch {channel} {nr}x{nc} {num_tones} tones "
          f"({count}/{len(head)} warmup frames)", flush=True)
    for source in (head, records):
        for rec in source:
            if _shape_key(rec) == key:
                yield rec


def sock_records(conn, idle_timeout, label):
    """Parse length-prefixed recvCSI records off a connected socket."""
    try:
        for report in read_reports(conn):
            rec = parse_frame(report)
            if rec is not None:
                yield rec
    except TimeoutError:
        print(f"[-] {label} idle {idle_timeout}s, dropping")
    except CorruptStreamError:
        print(f"[!] {label}: too many corrupt lengths, dropping")


def _configure(conn, idle_timeout):
    try:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    # create_connection leaves its own timeout on the socket when this is None.
    if idle_timeout:
        conn.settimeout(idle_timeout)


def _records(conn, idle_timeout, label, lock):
    records = sock_records(conn, idle_timeout, label)
    return shape_lock(records) if lock else records


def stream_records(port=8090, idle_timeout=None, lock=True):
    """Yield parsed records; blocks waiting for router connections."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(1)
    print(f"[+] listening on TCP :{port} (start router side now)")
    while True:
        conn, (host, _port) = srv.accept()
        _configure(conn, idle_timeout)
        print(f"[+] router connected: {host}")
        with conn:
            yield from _records(conn, idle_timeout, host, lock)
        print("[-] router disconnected; waiting for reconnect...")


def client_stream(host, port, idle_timeout=None, lock=True):
    """Yield parsed records from a hub/relay. Reconnects forever."""
    relay = f"relay {host}:{port}"
    while True:
        try:
            conn = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT_S)
        except OSError:
            print(f"[-] {relay} not up, retrying in {RETRY_S}s...")
            time.sleep(RETRY_S)
            continue
        _configure(conn, idle_timeout)
        print(f"[+] connected to {relay}")
        with conn:
            yield from _records(conn, idle_timeout, relay, lock)
        print("[-] relay closed; reconnecting...")
        time.sleep(RECONNECT_S)
