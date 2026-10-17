from apps.radar import link_bars

def test_link_bars_follow_shape():
    bars = link_bars([0.1, 0.2, 0.3, 0.4, 0.5, 0.6], nr=3, nc=2)
    assert len(bars) == 6
    assert bars[0]["label"] == "TX0→RX0"
    assert bars[1]["label"] == "TX1→RX0"
    assert bars[2]["label"] == "TX0→RX1"
