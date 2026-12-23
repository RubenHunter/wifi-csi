"""Synthetic CSI stream so demos run without radios."""
import time

import numpy as np

BURST_GAIN = 8.0
WANDER_POINTS = 8
WANDER_STEP_S = 90.0
BREATH_AMP = 0.35
BREATH_HZ = 0.25
BREATH_TONES = 40


def _burst_curve(nt, tf, p1):
    """Unit-variance tone curve with no mean or slope.

    sanitize() removes mean and slope, so only this shape survives it.
    """
    k = np.arange(nt, dtype=np.float64)
    x = k - k.mean()
    shape = x * x + np.sin(2 * np.pi * k / (8.0 + tf) + p1)
    shape -= shape.mean()
    shape -= x * (np.dot(x, shape) / float(np.dot(x, x)))
    std = float(shape.std())
    if std > 0.0:
        shape /= std
    return shape


class Stream:
    """Static multipath, slow gain wander, breathing, and random bursts.

    A burst is a dict: t start, dur seconds, amp, fd Doppler Hz, dom the
    dominant link, tf tone frequency, sf side sign, p1 phase.
    """

    def __init__(self, nr=2, nc=2, nt=56, channel=2437, rate_hz=1200):
        self.rng = np.random.default_rng()
        self.nr, self.nc, self.nt = nr, nc, nt
        self.channel = channel
        self.rate_hz = rate_hz
        n_links = nr * nc
        k = np.arange(nt, dtype=np.float64)
        common = 0.9 * np.sin(k / 5.3) + 0.4 * np.sin(k / 1.7 + 2.0)
        self.static_ph = [
            common + self.rng.normal(0, 0.15, nt).cumsum() * 0.02
            + self.rng.normal(0, 0.02, nt)
            for _ in range(n_links)]
        self.base_amp = np.linspace(170.0, 115.0, n_links)
        self.wander = [self.rng.normal(0, 1, WANDER_POINTS) for _ in range(n_links)]

    def _amp(self, link, t):
        pos = (t / WANDER_STEP_S) % WANDER_POINTS
        wander = np.interp(pos, np.arange(WANDER_POINTS), self.wander[link])
        return self.base_amp[link] * (1 + 0.05 * wander)

    @staticmethod
    def _envelope(burst, t):
        """Half-sine burst strength at t. 0 outside the burst."""
        if burst is None:
            return 0.0
        u = (t - burst["t"]) / burst["dur"]
        return burst["amp"] * np.sin(np.pi * u) if 0.0 <= u < 1.0 else 0.0

    def _burst_phase(self, burst, env, link, t, curve):
        fd, p1 = burst["fd"], burst["p1"]
        slow = np.sin(2 * np.pi * fd * t + p1)
        fast = np.sin(2 * np.pi * (3.0 * fd + 1.5) * t + p1)
        gain = 1.0 if link == burst["dom"] else 0.35 + 0.25 * np.sin(t * 2.0 + link)
        side = burst["sf"] * (1.0 if link >= self.nc else -1.0)
        return (gain * env * slow + env * 0.28 * side
                + BURST_GAIN * gain * env * (slow + fast) * curve)

    def frame(self, t, burst):
        """One record at simulated time t, in the shape parse_frame returns."""
        rng = self.rng
        env = self._envelope(burst, t)
        curve = _burst_curve(self.nt, burst["tf"], burst["p1"]) if env > 0 else None
        breath = (BREATH_AMP * np.sin(2 * np.pi * BREATH_HZ * t)
                  * (np.arange(self.nt) < BREATH_TONES))
        csi = np.empty((self.nr, self.nc, self.nt), dtype=np.complex64)
        for link in range(self.nr * self.nc):
            r, c = divmod(link, self.nc)
            ph = self.static_ph[link] + rng.normal(0, 0.02, self.nt)
            amp_burst = 0.0
            if env > 0:
                ph += self._burst_phase(burst, env, link, t, curve)
                amp_burst = 0.01 * env * (1.0 if link == burst["dom"] else 0.4)
            if r == 1:
                ph += breath
            amp = self._amp(link, t) * (1 + amp_burst + rng.normal(0, 0.006))
            csi[r, c] = amp * np.exp(1j * ph)
        return dict(
            tstamp=int(time.monotonic() * 1e6), channel=self.channel,
            rate=100, chanbw=40 if self.nt > 56 else 20,
            num_tones=self.nt, nr=self.nr, nc=self.nc,
            rssi=39 + int(rng.integers(0, 5)),
            rssi0=39, rssi1=35, rssi2=33, noise=30, phyerr=0,
            csi=csi, payload=b"")

    def _new_burst(self, t):
        rng = self.rng
        # (dur, amp, fd) as (minimum, random span)
        if rng.random() < 0.35:
            kind, spans = "jump", ((0.4, 0.4), (0.35, 0.2), (2.8, 1.6))
        elif rng.random() < 0.45:
            kind, spans = "crouch", ((1.0, 0.8), (0.35, 0.2), (0.2, 0.2))
        else:
            kind, spans = "wave", ((0.7, 0.6), (0.16, 0.14), (0.8, 0.9))
        dur, amp, fd = (low + rng.random() * span for low, span in spans)
        return dict(
            t=t, dur=dur, amp=amp, fd=fd, kind=kind,
            dom=int(rng.integers(0, self.nr * self.nc)),
            tf=1.5 + rng.random() * 3.0,
            sf=1 if rng.random() < 0.5 else -1,
            p1=rng.uniform(0, 6.28))

    def gen(self):
        """Yield frames forever at rate_hz, with a burst every 5 to 10 s."""
        t = 0.0
        i = 0
        start = time.monotonic()
        next_burst = 4.0 + self.rng.random() * 3.0
        burst = None
        while True:
            if t >= next_burst:
                burst = self._new_burst(t)
                next_burst = t + 5.0 + self.rng.random() * 5.0
            yield self.frame(t, burst)
            i += 1
            t += 1.0 / self.rate_hz
            ahead = start + i / self.rate_hz - time.monotonic()
            if ahead > 0:
                time.sleep(ahead)
