"""One way to run a command on a router over SSH."""
import subprocess


def run(host, remote, **kwargs):
    """Run remote on host as root. kwargs go to subprocess.run.

    The routers only offer ssh-rsa host keys. BatchMode fails instead of
    prompting for a password nobody can see.
    """
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "HostKeyAlgorithms=+ssh-rsa",
        "-o", "ConnectTimeout=5",
        "-o", "StrictHostKeyChecking=accept-new",
        f"root@{host}",
        remote,
    ]
    return subprocess.run(cmd, check=False, **kwargs)
