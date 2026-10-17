"""csi up, down, status, and router commands. up never SSHs."""
import argparse
import shlex
import socket
import subprocess
import sys
from pathlib import Path

from csi.bands import load
from csi.hub import STATUS_PATH

FIVE_G_WARNING = "5 GHz is not a working demo. It false-triggers. Only 2.4 GHz has run sensibly in real time. The extra channel, the third antenna, and the wider channel are theoretical. Continuing because you passed --band 5g."

REPO = Path(__file__).resolve().parents[1]
UNIT_SRC = REPO / "deploy" / "systemd"
UNIT_DST = Path.home() / ".config" / "systemd" / "user"
ENV_PATH = Path.home() / ".config" / "csi-wifi" / "env"
ROUTER_DIR = REPO / "deploy" / "router"
HUB_UNIT = "csi-hub.service"
UNIT_NAMES = (
    "csi-hub.service",
    "csi-radar.service",
    "csi-gestures.service",
    "csi-vital.service",
)
START_ORDER = ("csi-hub", "csi-radar", "csi-gestures", "csi-vital")


def build_parser():
    parser = argparse.ArgumentParser(prog="csi")
    sub = parser.add_subparsers(dest="command", required=True)

    up = sub.add_parser("up")
    up.add_argument("--band", default="24g", choices=("24g", "5g"))
    up.add_argument("--sim", action="store_true")

    sub.add_parser("down")
    sub.add_parser("status")

    router = sub.add_parser("router")
    rsub = router.add_subparsers(dest="router_command", required=True)

    stream = rsub.add_parser("stream")
    stream.add_argument("--pc-ip", default=None)
    stream.add_argument("--band", default="24g", choices=("24g", "5g"))

    flood = rsub.add_parser("flood")
    flood.add_argument("--band", default="24g", choices=("24g", "5g"))

    setup = rsub.add_parser("setup")
    setup.add_argument("--band", default="24g", choices=("24g", "5g"))
    return parser


def _systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], check=False)


def _write_env(band, sim):
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    flag = "1" if sim else "0"
    ENV_PATH.write_text(f"CSI_BAND={band}\nCSI_SIM={flag}\n", encoding="utf-8")


def _render_unit(name, band, sim):
    text = (UNIT_SRC / name).read_text(encoding="utf-8")
    text = (
        text.replace("@PYTHON@", sys.executable)
        .replace("@REPO@", str(REPO))
        .replace("@BAND@", band)
    )
    if sim and name != HUB_UNIT:
        text = text.replace(f"--band {band}\n", f"--band {band} --sim\n")
    if "${CSI_BAND}" in text:
        raise SystemExit("refusing to install a unit that still expands CSI_BAND")
    return text


def _install_units(band, sim):
    UNIT_DST.mkdir(parents=True, exist_ok=True)
    for name in UNIT_NAMES:
        (UNIT_DST / name).write_text(_render_unit(name, band, sim), encoding="utf-8")


def cmd_up(args):
    if args.band == "5g":
        print(FIVE_G_WARNING, flush=True)
    load(args.band)
    _write_env(args.band, args.sim)
    _install_units(args.band, args.sim)
    reloaded = _systemctl("daemon-reload")
    if reloaded.returncode != 0:
        return reloaded.returncode
    _systemctl("stop", *START_ORDER)
    names = [name for name in START_ORDER if not (args.sim and name == "csi-hub")]
    return _systemctl("start", *names).returncode


def cmd_down():
    return _systemctl("stop", *START_ORDER).returncode


def cmd_status():
    for name in START_ORDER:
        result = subprocess.run(
            ["systemctl", "--user", "is-active", name],
            check=False,
            capture_output=True,
            text=True,
        )
        state = result.stdout.strip() or "unknown"
        print(f"{name}: {state}")
    path = Path(STATUS_PATH)
    if path.is_file():
        print(path.read_text(encoding="utf-8"), end="")
    return 0


def _ssh(host, remote, script):
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "ConnectTimeout=5",
        "-o", "StrictHostKeyChecking=accept-new",
        f"root@{host}",
        remote,
    ]
    with script.open("rb") as fh:
        return subprocess.run(cmd, stdin=fh, check=False)


def _assignments(env):
    return " ".join(
        f"{key}={shlex.quote(str(value))}" for key, value in env.items()
    )


def _direct(env, args):
    prefix = _assignments(env)
    argv = " ".join(shlex.quote(str(arg)) for arg in args)
    body = f"sh -s -- {argv}".strip()
    if prefix:
        body = f"{prefix} {body}"
    return body


def _nested(tx, env):
    return f'ssh -y root@{tx} "{_assignments(env)} sh -s"'


def _script(name):
    path = ROUTER_DIR / name
    if not path.is_file():
        print(f"missing {path}", file=sys.stderr)
        return None
    return path


def _pc_ip(args, lab):
    ip = args.pc_ip or lab.get("pc_ip") or ""
    if not ip:
        print("missing PC address", file=sys.stderr)
        return None
    return ip


def cmd_stream(args):
    try:
        conn = socket.create_connection(("127.0.0.1", 8090), timeout=1)
    except ConnectionRefusedError:
        print("127.0.0.1:8090 refused", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"127.0.0.1:8090: {exc}", file=sys.stderr)
        return 1
    conn.close()
    band = load(args.band)
    ip = _pc_ip(args, band["lab"])
    if ip is None:
        return 1
    script = _script("start-stream.sh")
    if script is None:
        return 1
    rx = band["lab"]["rx_lan"]
    remote = "killall recvCSI nc cat >/dev/null 2>&1; " + _direct(
        {}, [ip, band["lab"]["hub_listen"]]
    )
    result = _ssh(rx, remote, script)
    if result.returncode != 0:
        print(f"ssh root@{rx} failed", file=sys.stderr)
        return 1
    return 0


def _link_env(band, role):
    return {
        "SSID": band["ssid"],
        "CHANNEL": band["channel"],
        "HTMODE": band["htmode"],
        "LINK_IP": band["link_rx"] if role == "rx" else band["link_tx"],
        "PSK": band["lab"]["psk"],
        "ROLE": role,
    }


def cmd_flood(args):
    band = load(args.band)
    script = _script("start-send.sh")
    if script is None:
        return 1
    rx = band["lab"]["rx_lan"]
    tx = band["lab"]["tx_mgmt"]
    env = {
        "SSID": band["ssid"],
        "MCS_FAMILY": band["mcs_family"],
        "MCS": band["mcs"],
    }
    result = _ssh(rx, _nested(tx, env), script)
    if result.returncode != 0:
        print(f"ssh root@{tx} via root@{rx} failed", file=sys.stderr)
        return 1
    return 0


def cmd_setup(args):
    if args.band == "5g":
        print(FIVE_G_WARNING, flush=True)
    band = load(args.band)
    script = _script("setup-link.sh")
    if script is None:
        return 1
    rx = band["lab"]["rx_lan"]
    tx = band["lab"]["tx_mgmt"]
    result = _ssh(rx, _direct(_link_env(band, "rx"), []), script)
    if result.returncode != 0:
        print(f"ssh root@{rx} failed", file=sys.stderr)
        return 1
    result = _ssh(rx, _nested(tx, _link_env(band, "tx")), script)
    if result.returncode != 0:
        print(f"ssh root@{tx} via root@{rx} failed", file=sys.stderr)
        return 1
    return 0


def _run(args):
    if args.command == "up":
        return cmd_up(args)
    if args.command == "down":
        return cmd_down()
    if args.command == "status":
        return cmd_status()
    if args.command == "router":
        if args.router_command == "stream":
            return cmd_stream(args)
        if args.router_command == "flood":
            return cmd_flood(args)
        if args.router_command == "setup":
            return cmd_setup(args)
    return 2


def main(argv=None):
    raise SystemExit(_run(build_parser().parse_args(argv)))


if __name__ == "__main__":
    main()
