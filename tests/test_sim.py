import numpy as np

from csi.bands import load
from csi.gesture import GestureEngine
from csi.motion import index
from csi.phase import sanitize
from csi.sim import Stream


def test_channel_follows_constructor():
    rec = next(Stream(nr=3, nc=2, nt=114, channel=5180, rate_hz=100000).gen())
    assert rec["channel"] == 5180
    assert rec["csi"].shape == (3, 2, 114)
    assert rec["chanbw"] == 40


def test_wave_burst_survives_sanitize():
    s = Stream(nr=2, nc=2, nt=56, channel=2437, rate_hz=1200)
    burst = dict(dur=0.7, amp=0.16, fd=0.8, t=0.0, dom=0, kind="wave",
                 tf=1.5, sf=1, p1=0.4)
    still = sanitize(s.frame(0.0, None)["csi"])
    mid = sanitize(s.frame(0.35, burst)["csi"])
    assert float(np.std(mid - still)) > 0.05
    fs = s.rate_hz
    frames = [s.frame(i / fs, burst)["csi"] for i in range(fs)]
    assert index(np.stack([sanitize(c) for c in frames[-1000:]])) > 0.06
    eng = GestureEngine(thr=load("24g")["gesture"], calib_s=100)
    for i, csi in enumerate(frames):
        eng.add(csi, t=i / fs)
    feats = eng.features()
    act = feats["s1"] + feats["s2"] + feats["s3"] + feats["s4"]
    assert act > 3e-2
