from pathlib import Path

from csi.bands import load


def test_default_band_is_24g():
    band = load("24g", root=Path("config"))
    assert band["experimental"] is False
    assert band["ssid"] == "CSI-LINK"
    assert band["channel"] == 6
    assert band["gesture"]["wave_act"] == 3e-2
    assert band["zone"] is False
    assert band["aoa"] is False
    assert band["phase"] == "sanitize"
    assert band["decimate"] == 1


def test_5g_is_experimental():
    band = load("5g", root=Path("config"))
    assert band["experimental"] is True
    assert band["tones"] == 114
    assert band["phase"] == "coherent"
    assert band["gesture"]["wave_act"] == 6e-4
