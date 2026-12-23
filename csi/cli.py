"""csi up, down, status, and router commands. up never SSHs."""
import argparse
import shlex
import socket
import subprocess
import sys
from pathlib import Path

from csi import ssh
from csi.bands import BAND_NAMES, DEFAULT_BAND, load
from csi.hub import STATUS_PATH

FIVE_G_WARNING = (
    "5 GHz is not a working demo. It false-triggers. Only 2.4 GHz has run "
    "sensibly in real time. The extra channel, the third antenna, and the "
    "wider channel are theoretical. Continuing because you passed --band 5g."
)

REPO = Path(__file__).resolve().parents[1]
UNIT_SRC = REPO / "deploy" / "systemd"
UNIT_DST = Path.home() / ".config" / "systemd" / "user"
ENV_PATH = Path.home() / ".config" / "csi-wifi" / "env"
ROUTER_DIR = REPO / "deploy" / "router"

HUB_UNIT = "csi-hub.service"
APP_UNITS = ("csi-radar.service", "csi-gestures.service", "csi-vital.service")
UNITS = (HUB_UNIT, *APP_UNITS)


class CommandError(Exception):
    """A command cannot continue. The message goes to stderr."""


def _add_band(parser):
    parser.add_argument("--band", default=DEFAULT_BAND, choices=BAND_NAMES)


def build_parser():
    parser = argparse.ArgumentParser(prog="csi")
    sub = parser.add_subparsers(dest="command", required=True)

    up = sub.add_parser("up", help="install and start the user units")
    _add_band(up)
    up.add_argument("--sim", action="store_true", help="no hub, no radios")
    up.set_defaults(func=cmd_up)

    down = sub.add_parser("down", help="stop the user units")
    down.set_defaults(func=cmd_down)

    status = sub.add_parser("status", help="show unit state and the last hub frame")
    status.set_defaults(func=cmd_status)

    router = sub.add_parser("router", help="run a script on the routers over SSH")
    rsub = router.add_subparsers(dest="router_command", required=True)

    stream = rsub.add_parser("stream", help="start recvCSI on RX")
    stream.add_argument("--pc-ip", default=None)
    _add_band(stream)
    stream.set_defaults(func=cmd_stream)

    flood = rsub.add_parser("flood", help="start sendData on TX")
    _add_band(flood)
    flood.set_defaults(func=cmd_flood)

    setup = rsub.add_parser("setup", help="apply the band config to both routers")
    _add_band(setup)
    setup.set_defaults(func=cmd_setup)
    return parser


def _systemctl(*args, **kwargs):
    return subprocess.run(["systemctl", "--user", *args], check=False, **kwargs)


def _write_env(band, sim):
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.write_text(f"CSI_BAND={band}\nCSI_SIM={int(sim)}\n", encoding="utf-8")


def _render_unit(name, band, sim):
    text = (UNIT_SRC / name).read_text(encoding="utf-8")
    text = (
        text.replace("@PYTHON@", sys.executable)
        .replace("@REPO@", str(REPO))
        .replace("@BAND@", band)
    )
    if sim and name != HUB_UNIT:
        text = text.replace(f"--band {band}\n", f"--band {band} --sim\n")
    return text


def _install_units(band, sim):
    UNIT_DST.mkdir(parents=True, exist_ok=True)
    for name in UNITS:
        (UNIT_DST / name).write_text(_render_unit(name, band, sim), encoding="utf-8")


def _warn_if_5g(band):
    if band == "5g":
        print(FIVE_G_WARNING, flush=True)


def cmd_up(args):
    _warn_if_5g(args.band)
    load(args.band)
    _write_env(args.band, args.sim)
    _install_units(args.band, args.sim)
    reloaded = _systemctl("daemon-reload")
    if reloaded.returncode != 0:
        return reloaded.returncode
    _systemctl("stop", *UNITS)
    return _systemctl("start", *(APP_UNITS if args.sim else UNITS)).returncode


def cmd_down(_args):
    return _systemctl("stop", *UNITS).returncode


def cmd_status(_args):
    for name in UNITS:
        result = _systemctl("is-active", name, capture_output=True, text=True)
        state = result.stdout.strip() or "unknown"
        print(f"{name.removesuffix('.service')}: {state}")
    if STATUS_PATH.is_file():
        print(STATUS_PATH.read_text(encoding="utf-8"), end="")
    return 0


def _assignments(env):
    return " ".join(
        f"{key}={shlex.quote(str(value))}" for key, value in env.items()
    )


def _run_script(host, remote, name, target):
    """Feed a deploy/router script to the shell that remote starts on host."""
    path = ROUTER_DIR / name
    if not path.is_file():
        raise CommandError(f"missing {path}")
    with path.open("rb") as fh:
        result = ssh.run(host, remote, stdin=fh)
    if result.returncode != 0:
        raise CommandError(f"ssh {target} failed")


def _run_on_rx(lab, name, env=None, args=(), before=""):
    rx = lab["rx_lan"]
    argv = " ".join(shlex.quote(str(arg)) for arg in args)
    remote = f"{before}{_assignments(env or {})} sh -s -- {argv}".strip()
    _run_script(rx, remote, name, f"root@{rx}")


def _run_on_tx(lab, name, env):
    """TX has no cable to the PC. Hop through RX with dropbear's -y."""
    rx, tx = lab["rx_lan"], lab["tx_mgmt"]
    remote = f'ssh -y root@{tx} "{_assignments(env)} sh -s"'
    _run_script(rx, remote, name, f"root@{tx} via root@{rx}")


def _require_listener(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except ConnectionRefusedError:
        raise CommandError(f"127.0.0.1:{port} refused") from None
    except OSError as exc:
        raise CommandError(f"127.0.0.1:{port}: {exc}") from exc


def cmd_stream(args):
    lab = load(args.band)["lab"]
    _require_listener(lab["hub_listen"])
    pc_ip = args.pc_ip or lab.get("pc_ip")
    if not pc_ip:
        raise CommandError("missing PC address")
    _run_on_rx(lab, "start-stream.sh", args=(pc_ip, lab["hub_listen"]),
               before="killall recvCSI nc cat >/dev/null 2>&1; ")
    return 0


def cmd_flood(args):
    band = load(args.band)
    _run_on_tx(band["lab"], "start-send.sh", {
        "SSID": band["ssid"],
        "MCS_FAMILY": band["mcs_family"],
        "MCS": band["mcs"],
    })
    return 0


def _link_env(band, role):
    return {
        "SSID": band["ssid"],
        "CHANNEL": band["channel"],
        "HTMODE": band["htmode"],
        "LINK_IP": band[f"link_{role}"],
        "PSK": band["lab"]["psk"],
        "ROLE": role,
    }


def cmd_setup(args):
    _warn_if_5g(args.band)
    band = load(args.band)
    _run_on_rx(band["lab"], "setup-link.sh", env=_link_env(band, "rx"))
    _run_on_tx(band["lab"], "setup-link.sh", _link_env(band, "tx"))
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        code = args.func(args)
    except CommandError as exc:
        print(exc, file=sys.stderr)
        code = 1
    raise SystemExit(code)


if __name__ == "__main__":
    main()
