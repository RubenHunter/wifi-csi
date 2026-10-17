from pathlib import Path


def test_stream_script_has_no_wrong_default():
    text = Path("deploy/router/start-stream.sh").read_text()
    assert "192.168.1.10" not in text
    assert "PC_IP" in text


def test_stream_rejects_empty_args_in_text():
    text = Path("deploy/router/start-stream.sh").read_text()
    assert '[ -z "$PC_IP" ]' in text
    assert '[ -z "$PORT" ]' in text
    assert "exit 1" in text
    assert "${1:-" not in text
    assert "${2:-" not in text
    assert "FIFO=/tmp/csi.fifo" in text
    assert "recvCSI $FIFO" in text
    assert "cat $FIFO | nc $PC_IP $PORT" in text
    assert "sleep 2" in text
    assert "ar9003_csi" in text
    assert "pkill" not in text
    assert "rmmod" not in text


def test_send_script_pins_mcs_from_env():
    text = Path("deploy/router/start-send.sh").read_text()
    assert "$SSID" in text
    assert "$MCS_FAMILY" in text
    assert "$MCS" in text
    assert "iw dev $IFACE set bitrates $MCS_FAMILY $MCS" in text
    assert "sendData $IFACE $DST 1000" in text
    assert 'ESSID: \\"$SSID\\"' in text or 'ESSID: "$SSID"' in text
    assert "auto rate on 5 GHz yields zero CSI" in text
    assert "do not remove the pin" in text
    assert "CSI-LINK" not in text
    assert "ht-mcs-2.4" not in text
    assert "ht-mcs-5" not in text
    assert "192.168.1.10" not in text


def test_setup_script_takes_band_from_env():
    text = Path("deploy/router/setup-link.sh").read_text()
    for name in ("$SSID", "$CHANNEL", "$HTMODE", "$LINK_IP", "$PSK", "$ROLE"):
        assert name in text
    assert "192.168.1.10" not in text
    assert "csi-demo-123" not in text
    assert "not a working demo" not in text
    assert "false-triggers" not in text
    assert '[ "$CHANNEL" = "36" ]' in text
    assert "HT40" in text
    assert "11a" in text
    assert "11g" in text
    assert "mode=ap" in text
    assert "wifi_link" in text
    assert "mode=sta" in text
    assert "wwan_txlink" in text
    assert "/etc/modules.d/zz-csi" in text
    assert "ar9003_csi" in text
    assert "uci commit" in text
    assert "/etc/init.d/network restart" not in text
    assert "/etc/init.d/network reload" in text
    commit = text.index("uci commit")
    reload = text.index("/etc/init.d/network reload", commit)
    wifi = text.index("wifi up", reload)
    tail = text[wifi:]
    assert "ifup wifi_link" in tail
    assert "ifup wwan_txlink" in tail
    assert "exit 1" in text
