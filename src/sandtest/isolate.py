"""Cut the network for one run while leaving localhost working."""

from __future__ import annotations

import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


class Unsupported(RuntimeError):
    """This machine cannot isolate the network (no user namespaces, no sandbox-exec)."""


# Runs inside the new network namespace: bring the loopback interface up, then exec the
# command. A fresh namespace starts with "lo" down, which would break every test that
# talks to a server on localhost and blame it on the network.
LO_UP = r"""
import fcntl, os, socket, struct, sys
SIOCGIFFLAGS, SIOCSIFFLAGS, IFF_UP = 0x8913, 0x8914, 0x1
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    req = struct.pack("16sH", b"lo", 0)
    flags = struct.unpack("16sH", fcntl.ioctl(s, SIOCGIFFLAGS, req))[1]
    fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH", b"lo", flags | IFF_UP))
except OSError as exc:
    print(f"sandtest: could not bring up loopback: {exc}", file=sys.stderr)
os.execvp(sys.argv[1], sys.argv[1:])
"""

# macOS: deny outbound traffic except to localhost. DNS still answers (it goes through a
# local daemon), but every real connection fails, the same way a sandbox without egress fails.
SEATBELT = """(version 1)
(allow default)
(deny network-outbound (remote ip))
(allow network-outbound (remote ip "localhost:*"))
"""


@lru_cache(maxsize=1)
def linux_unshare() -> str | None:
    """Path to unshare if unprivileged user + network namespaces work here."""
    tool = shutil.which("unshare")
    if not tool:
        return None
    try:
        probe = subprocess.run(
            [tool, "--user", "--map-root-user", "--net", "true"],
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return tool if probe.returncode == 0 else None


def network_wrapper(tmp: Path) -> tuple[list[str], str]:
    """Argv to put in front of the test command so it runs without network."""
    if sys.platform.startswith("linux"):
        tool = linux_unshare()
        if tool:
            return [
                tool,
                "--user",
                "--map-root-user",
                "--net",
                "--",
                sys.executable,
                "-c",
                LO_UP,
            ], "network namespace"
        raise Unsupported("unprivileged user namespaces are disabled (try: sysctl kernel.unprivileged_userns_clone=1)")
    if sys.platform == "darwin":
        tool = shutil.which("sandbox-exec")
        if tool:
            profile = tmp / "no-network.sb"
            profile.write_text(SEATBELT, encoding="utf-8")
            return [tool, "-f", str(profile)], "sandbox-exec profile"
        raise Unsupported("sandbox-exec not found")
    raise Unsupported(f"network isolation is not supported on {sys.platform}")


def control_wrapper() -> list[str]:
    """Same namespace setup minus the network cut, to tell 'no network' apart from 'uid 0'.

    On Linux the command runs as root inside its user namespace. A test that checks file
    permissions can fail for that reason alone. The control run keeps the network but keeps
    the user namespace, so such a failure shows up in both and is not blamed on the network.
    """
    if sys.platform.startswith("linux") and linux_unshare():
        return [linux_unshare(), "--user", "--map-root-user", "--"]
    return []
