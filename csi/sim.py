"""Synthetic CSI stream so demos run without radios."""
import time
import numpy as np

BURST = 8.0


def _burst_curve(nt, tf, p1):
    k = np.arange(nt, dtype=np.float64)
    x = k - k.mean()
    shape = x * x + np.sin(2 * np.pi * k / (8.0 + tf) + p1)
    shape -= shape.mean()
    den = float(np.dot(x, x))
    shape -= x * (np.dot(x, shape) / den)
    std = float(shape.std())
    if std > 0.0:
        shape /= std
    return shape


class Stream:
    def __init__(self, nr=2, nc=2, nt=56, channel=2437, rate_hz=1200):
        self.rng = np.random.default_rng()
        self.nr, self.nc, self.nt = nr, nc, nt
        self.channel = channel
        self.rate_hz = rate_hz
        nl = nr * nc
        k = np.arange(self.nt, dtype=np.float64)
        common = 0.9 * np.sin(k / 5.3) + 0.4 * np.sin(k / 1.7 + 2.0)
        self.static_ph = []
        for _ in range(nl):
            self.static_ph.append(
                common + self.rng.normal(0, 0.15, self.nt).cumsum() * 0.02
                + self.rng.normal(0, 0.02, self.nt))
        self.base_amp = np.linspace(170.0, 115.0, nl)
        self.wander = [self.rng.normal(0, 1, 8) for _ in range(nl)]
        self.breath_amp = 0.35
        self.breath_f = 0.25

    def _amp(self, l, t):
        w = self.wander[l]
        i = (t / 90.0) % 8.0
        return self.base_amp[l] * (1 + 0.05 * np.interp(i % 8, np.arange(8), w))

    def frame(self, t, burst):
        rng = self.rng
        e = 0.0
        dom = 0
        fd = tf = p1 = 0.0
        sf = 0
        if burst is not None:
            u = (t - burst["t"]) / burst["dur"]
            if 0.0 <= u < 1.0:
                e = burst["amp"] * np.sin(np.pi * u)
                dom, fd, p1 = burst["dom"], burst["fd"], burst["p1"]
                tf = burst["tf"]
                sf = burst["sf"]
        k = np.arange(self.nt, dtype=np.float64)
        curve = osc = None
        if e > 0:
            curve = _burst_curve(self.nt, tf, p1)
            osc = (np.sin(2 * np.pi * fd * t + p1)
                   + np.sin(2 * np.pi * (3.0 * fd + 1.5) * t + p1))
        csi = np.empty((self.nr, self.nc, self.nt), dtype=np.complex64)
        for l in range(self.nr * self.nc):
            r, c = l // self.nc, l % self.nc
            ph = self.static_ph[l] + rng.normal(0, 0.02, self.nt)
            if e > 0:
                g = 1.0 if l == dom else 0.35 + 0.25 * np.sin(t * 2.0 + l)
                ph += g * e * np.sin(2 * np.pi * fd * t + p1)
                ph += e * 0.28 * sf * (1.0 if r > 0 else -1.0)
                ph += BURST * g * e * osc * curve
            if r == 1:
                ph += self.breath_amp * np.sin(
                    2 * np.pi * self.breath_f * t) * (k < 40)
            amp = self._amp(l, t) * (1 + 0.01 * e * (1.0 if l == dom else 0.4)
                                     + rng.normal(0, 0.006))
            csi[r, c] = (amp * np.exp(1j * ph)).astype(np.complex64)
        return dict(
            tstamp=int(time.monotonic() * 1e6), channel=self.channel,
            rate=100, chanbw=40 if self.nt > 56 else 20,
            num_tones=self.nt, nr=self.nr, nc=self.nc,
            rssi=39 + int(rng.integers(0, 5)),
            rssi0=39, rssi1=35, rssi2=33, noise=30, phyerr=0,
            csi=csi, payload=b"")

    def gen(self):
        rng = self.rng
        t = 0.0
        i = 0
        t0 = time.monotonic()
        dt = 1.0 / self.rate_hz
        nxt_burst = 4.0 + rng.random() * 3.0
        burst = None
        while True:
            if t >= nxt_burst:
                kind = ("jump" if rng.random() < 0.35 else
                        "crouch" if rng.random() < 0.45 else "wave")
                if kind == "wave":
                    burst = dict(dur=0.7 + rng.random() * 0.6,
                                 amp=0.16 + rng.random() * 0.14,
                                 fd=0.8 + rng.random() * 0.9)
                elif kind == "jump":
                    burst = dict(dur=0.4 + rng.random() * 0.4,
                                 amp=0.35 + rng.random() * 0.2,
                                 fd=2.8 + rng.random() * 1.6)
                else:
                    burst = dict(dur=1.0 + rng.random() * 0.8,
                                 amp=0.35 + rng.random() * 0.2,
                                 fd=0.2 + rng.random() * 0.2)
                burst.update(t=t, dom=int(rng.integers(0, self.nr * self.nc)),
                             kind=kind, tf=1.5 + rng.random() * 3.0,
                             sf=1 if rng.random() < 0.5 else -1,
                             p1=rng.uniform(0, 6.28))
                nxt_burst = t + 5.0 + rng.random() * 5.0
            if burst is not None and (t - burst["t"]) / burst["dur"] >= 1.0:
                burst = None
            yield self.frame(t, burst)
            i += 1
            t += dt
            sl = t0 + i * dt - time.monotonic()
            if sl > 0:
                time.sleep(sl)
