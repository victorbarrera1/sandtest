"""Command line: sandtest [options] [-- test command]."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from sandtest import __version__
from sandtest.conditions import CONDITIONS
from sandtest.engine import analyse
from sandtest.report import as_json, markdown, text


def guess_command(cwd: Path) -> list[str] | None:
    """Pick the obvious test command when none is given."""
    if any((cwd / f).exists() for f in ("pytest.ini", "conftest.py", "tests/conftest.py")):
        return ["python", "-m", "pytest", "-q"]
    pyproject = cwd / "pyproject.toml"
    if pyproject.exists() and "[tool.pytest" in pyproject.read_text(encoding="utf-8", errors="replace"):
        return ["python", "-m", "pytest", "-q"]
    if (cwd / "go.mod").exists():
        return ["go", "test", "./..."]
    pkg = cwd / "package.json"
    if pkg.exists():
        try:
            scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts", {})
        except ValueError:
            scripts = {}
        if "test" in scripts:
            manager = "npm"
            for lock, name in (
                ("pnpm-lock.yaml", "pnpm"),
                ("yarn.lock", "yarn"),
                ("bun.lockb", "bun"),
                ("bun.lock", "bun"),
            ):
                if (cwd / lock).exists():
                    manager = name
            return [manager, "test"]
    if (cwd / "tests").is_dir():
        return ["python", "-m", "pytest", "-q"]
    return None


def parse_list(value: str) -> list[str]:
    items = [v.strip() for v in value.split(",") if v.strip()]
    bad = [v for v in items if v not in CONDITIONS]
    if bad:
        raise argparse.ArgumentTypeError(
            f"unknown condition(s): {', '.join(bad)} (choose from {', '.join(CONDITIONS)})"
        )
    return items


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sandtest",
        description="Run your tests the way a coding agent's sandbox will: no network, another time zone, "
        "the C locale, an empty HOME and a clean environment. Reports which tests break, and why.",
        epilog="examples:\n  sandtest\n  sandtest -- pytest -q tests/\n  sandtest --only network -- go test ./...\n"
        "  sandtest --format markdown -- npm test >> AGENTS.md\n  sandtest -- ./run-tests.sh --junit {junit}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--only",
        type=parse_list,
        metavar="LIST",
        help="conditions to run (default: all): " + ",".join(CONDITIONS),
    )
    p.add_argument(
        "--skip",
        type=parse_list,
        metavar="LIST",
        default=[],
        help="conditions to leave out",
    )
    p.add_argument(
        "--timeout",
        type=float,
        metavar="SECONDS",
        help="stop a run after this long (default: none)",
    )
    p.add_argument(
        "--no-confirm",
        action="store_true",
        help="don't re-run a condition to rule out flaky tests",
    )
    p.add_argument(
        "--keep-env",
        action="append",
        default=[],
        metavar="NAME",
        help="variable the 'env' condition keeps",
    )
    p.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    p.add_argument("-C", dest="cwd", type=Path, default=Path("."), help="run in this folder")
    p.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit 0 even when tests break (report only)",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="no progress lines on stderr")
    p.add_argument("--version", action="version", version=f"sandtest {__version__}")
    p.add_argument("command", nargs=argparse.REMAINDER, help="test command, after --")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    command = list(args.command)
    if command[:1] == ["--"]:
        command = command[1:]
    if len(command) == 1 and " " in command[0]:
        command = shlex.split(command[0])
    cwd = args.cwd.resolve()
    if not command:
        guessed = guess_command(cwd)
        if not guessed:
            print(
                "sandtest: no test command given and none found. Try: sandtest -- <your test command>",
                file=sys.stderr,
            )
            return 2
        command = guessed
    names = [n for n in (args.only or list(CONDITIONS)) if n not in args.skip]

    def progress(msg: str) -> None:
        if not args.quiet and sys.stderr.isatty():
            print(
                f"\r\033[2Ksandtest: running {msg}…",
                end="",
                file=sys.stderr,
                flush=True,
            )

    report = analyse(
        command,
        cwd,
        names,
        timeout=args.timeout,
        confirm=not args.no_confirm,
        keep_env=set(args.keep_env),
        progress=progress,
    )
    if not args.quiet and sys.stderr.isatty():
        print("\r\033[2K", end="", file=sys.stderr, flush=True)
    render = {"text": text, "markdown": markdown, "json": as_json}[args.format]
    print(render(report))
    if report.baseline.skipped:
        return 2
    return 1 if report.findings and not args.exit_zero else 0


if __name__ == "__main__":
    raise SystemExit(main())
