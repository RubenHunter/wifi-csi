import subprocess

from csi import ssh
from csi.cli import FIVE_G_WARNING, build_parser


def test_warning_text_matches_spec():
    assert "not a working demo" in FIVE_G_WARNING
    assert "false-triggers" in FIVE_G_WARNING
    assert "--band 5g" in FIVE_G_WARNING


def test_up_parser_defaults_24g():
    args = build_parser().parse_args(["up"])
    assert args.band == "24g"
    assert args.sim is False


def _remote_commands(monkeypatch, argv):
    calls = []

    def fake_run(host, remote, **_kwargs):
        calls.append((host, " ".join(remote.split())))
        return subprocess.CompletedProcess([], 0)

    monkeypatch.setattr(ssh, "run", fake_run)
    args = build_parser().parse_args(argv)
    assert args.func(args) == 0
    return calls


def test_flood_hops_through_rx_with_the_rate_pin(monkeypatch):
    [(host, remote)] = _remote_commands(monkeypatch, ["router", "flood", "--band", "5g"])
    assert host == "192.168.1.1"
    assert remote == (
        'ssh -y root@10.66.1.1 "SSID=CSI-LINK-5G MCS_FAMILY=ht-mcs-5 MCS=8 sh -s"')


def test_setup_configures_rx_then_tx(monkeypatch):
    rx, tx = _remote_commands(monkeypatch, ["router", "setup"])
    assert "ROLE=rx" in rx[1] and "LINK_IP=10.66.1.2" in rx[1]
    assert "ROLE=tx" in tx[1] and "LINK_IP=10.66.1.1" in tx[1]
