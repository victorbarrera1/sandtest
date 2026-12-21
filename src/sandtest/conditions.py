"""The sandbox conditions sandtest applies, one at a time, on top of a baseline run."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# Variables kept by the "env" condition. Everything else is dropped, the way a fresh
# sandbox or CI runner starts without your shell's exports, tokens and API keys.
KEEP_ENV = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TERM",
    "TZ",
    "PYTHONPATH",
    "VIRTUAL_ENV",
    "GOPATH",
    "GOROOT",
    "GOCACHE",
    "GOMODCACHE",
    "GOFLAGS",
    "CARGO_HOME",
    "RUSTUP_HOME",
    "JAVA_HOME",
    "NVM_DIR",
    "PNPM_HOME",
    "BUN_INSTALL",
    "DENO_DIR",
    "UV_CACHE_DIR",
    "PIP_CACHE_DIR",
    # Windows needs these to start most programs at all.
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "PROGRAMDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
}

CONDITIONS = ("network", "tz", "locale", "home", "env")

DESCRIPTIONS = {
    "network": "no network (only localhost)",
    "tz": "a different time zone",
    "locale": "the C locale",
    "home": "an empty HOME",
    "env": "a clean environment",
}


@dataclass
class Plan:
    """How to start one run: extra wrapper argv in front of the command and the environment."""

    name: str
    env: dict[str, str]
    wrapper: list[str] = field(default_factory=list)
    note: str = ""
    cleanup: list[Path] = field(default_factory=list)


def local_utc_offset() -> int:
    """Seconds east of UTC for the time zone the baseline runs in."""
    return -(time.altzone if time.daylight and time.localtime().tm_isdst > 0 else time.timezone)


def pick_timezone(env: dict[str, str]) -> str:
    """UTC, unless you already run in UTC; then the farthest zone from it, so drift still shows."""
    tz = env.get("TZ", "")
    if tz in ("UTC", "Etc/UTC", "UTC0", "GMT", "Etc/GMT") or (not tz and local_utc_offset() == 0):
        return "Pacific/Kiritimati"
    return "UTC"


def tool_caches(home: Path) -> dict[str, str]:
    """Keep toolchain caches pointing at the real HOME so an empty HOME doesn't mean re-downloads."""
    keep: dict[str, str] = {}
    local = home / ".local"
    if local.is_dir():
        keep["PYTHONUSERBASE"] = str(local)
    for var, rel in (
        ("CARGO_HOME", ".cargo"),
        ("RUSTUP_HOME", ".rustup"),
        ("GOPATH", "go"),
    ):
        if (home / rel).is_dir():
            keep[var] = str(home / rel)
    go = shutil.which("go")
    if go:
        try:
            out = subprocess.run(
                [go, "env", "GOCACHE", "GOMODCACHE", "GOPATH"],
                capture_output=True,
                text=True,
                timeout=20,
            ).stdout.split("\n")
            for var, value in zip(("GOCACHE", "GOMODCACHE", "GOPATH"), out[:3], strict=False):
                if value.strip():
                    keep[var] = value.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return keep


def plan(name: str, base_env: dict[str, str], tmp: Path, keep_env: set[str] | None = None) -> Plan:
    """Build the run plan for one condition (or "baseline")."""
    env = dict(base_env)
    if name == "baseline":
        return Plan(name, env)
    if name == "network":
        from sandtest.isolate import network_wrapper

        wrapper, note = network_wrapper(tmp)
        return Plan(name, env, wrapper=wrapper, note=note)
    if name == "tz":
        zone = pick_timezone(env)
        env["TZ"] = zone
        return Plan(name, env, note=f"TZ={zone}")
    if name == "locale":
        for var in [k for k in env if k.startswith("LC_")]:
            del env[var]
        env["LANG"] = "C"
        env["LC_ALL"] = "C"
        return Plan(name, env, note="LANG=C LC_ALL=C")
    if name == "home":
        real_home = Path(base_env.get("HOME") or base_env.get("USERPROFILE") or Path.home())
        fake = tmp
        fake.mkdir(parents=True, exist_ok=True)
        for var, value in tool_caches(real_home).items():
            env.setdefault(var, value)
        env["HOME"] = str(fake)
        if sys.platform == "win32":
            env["USERPROFILE"] = str(fake)
        for var, rel in (
            ("XDG_CONFIG_HOME", ".config"),
            ("XDG_CACHE_HOME", ".cache"),
            ("XDG_DATA_HOME", ".local/share"),
        ):
            env[var] = str(fake / rel)
        # Global git config would otherwise still come from /etc or the old HOME.
        env["GIT_CONFIG_GLOBAL"] = str(fake / ".gitconfig")
        return Plan(name, env, note="HOME=<empty temp folder>", cleanup=[fake])
    if name == "env":
        keep = KEEP_ENV | (keep_env or set())
        upper = {k.upper(): k for k in env}
        kept = {upper[k]: env[upper[k]] for k in keep if k in upper}
        dropped = len(env) - len(kept)
        return Plan(name, kept, note=f"{dropped} variables removed")
    raise ValueError(f"unknown condition: {name}")


def remove_tree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def default_env() -> dict[str, str]:
    return dict(os.environ)
