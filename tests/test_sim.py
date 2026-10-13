from csi.sim import Stream

def test_channel_follows_constructor():
    rec = next(Stream(nr=3, nc=2, nt=114, channel=5180, rate_hz=100000).gen())
    assert rec["channel"] == 5180
    assert rec["csi"].shape == (3, 2, 114)
    assert rec["chanbw"] == 40
