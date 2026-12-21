"""Recognise the test runner and ask it for machine-readable results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PLACEHOLDER = "{junit}"
JS_MANAGERS = ("npm", "pnpm", "yarn", "bun")
WRAPPERS = (
    ("uv", "run"),
    ("poetry", "run"),
    ("pdm", "run"),
    ("hatch", "run"),
    ("pipenv", "run"),
    ("npx",),
    ("pnpx",),
)


@dataclass
class Prepared:
    argv: list[str]
    reporter: str  # "junit", "go-json" or "none"
    runner: str


def _skip_env(argv: list[str]) -> int:
    """Skip a leading `env A=1 B=2` or bare `A=1` assignments."""
    i = 1 if argv[:1] == ["env"] else 0
    while i < len(argv) and "=" in argv[i] and not argv[i].startswith("-") and argv[i].split("=", 1)[0].isidentifier():
        i += 1
    return i


def _strip_wrapper(argv: list[str]) -> int:
    """Index where the real tool starts, skipping `env X=1`, `uv run`, `poetry run`, `npx` and friends."""
    start = _skip_env(argv)
    rest = argv[start:]
    for prefix in WRAPPERS:
        if rest[: len(prefix)] == list(prefix):
            i = len(prefix)
            while i < len(rest) and rest[i].startswith("-"):
                i += 1
            return start + i
    return start


def _tool(argv: list[str]) -> tuple[str, int]:
    i = _strip_wrapper(argv)
    if i >= len(argv):
        return "", i
    name = Path(argv[i]).name.lower().removesuffix(".exe").removesuffix(".cmd")
    if name.startswith("python") and argv[i + 1 : i + 3] == ["-m", "pytest"]:
        return "pytest", i + 2
    return name, i


def runner_args(runner: str, junit: Path) -> list[str]:
    if runner == "pytest":
        return [f"--junitxml={junit}", "-o", "junit_family=xunit2"]
    if runner == "vitest":
        return ["--reporter=default", "--reporter=junit", f"--outputFile.junit={junit}"]
    if runner == "node":
        return [
            "--test-reporter=spec",
            "--test-reporter-destination=stdout",
            "--test-reporter=junit",
            f"--test-reporter-destination={junit}",
        ]
    return []


def _script_runner(script: str) -> str:
    words = script.replace("&&", " ").split()
    for word in words:
        if word in ("vitest", "pytest"):
            return word
        if word == "node" and "--test" in words:
            return "node"
    return ""


def prepare(argv: list[str], junit: Path, cwd: Path) -> Prepared:
    """Return the command to run plus how to read its per-test results."""
    if any(PLACEHOLDER in a for a in argv):
        return Prepared([a.replace(PLACEHOLDER, str(junit)) for a in argv], "junit", "custom")
    tool, i = _tool(argv)
    if tool in ("pytest", "py.test"):
        return Prepared(argv + runner_args("pytest", junit), "junit", "pytest")
    if tool == "vitest":
        extra = [] if "run" in argv[i + 1 : i + 2] or "--run" in argv else ["--run"]
        return Prepared(argv + extra + runner_args("vitest", junit), "junit", "vitest")
    if tool == "node" and "--test" in argv:
        at = argv.index("--test")
        return Prepared(
            argv[: at + 1] + runner_args("node", junit) + argv[at + 1 :],
            "junit",
            "node --test",
        )
    if tool == "go" and argv[i + 1 : i + 2] == ["test"]:
        extra = [] if "-json" in argv else ["-json"]
        return Prepared(argv[: i + 2] + extra + argv[i + 2 :], "go-json", "go test")
    if tool in JS_MANAGERS:
        rest = argv[i + 1 :]
        explicit_run = rest[:1] == ["run"]
        if explicit_run:
            rest = rest[1:]
        name = rest[0] if rest else ""
        if name == "t":
            name = "test"
        # `npm foo` is not a script call; `pnpm foo`, `yarn foo` and `bun foo` can be.
        if name and (explicit_run or name == "test" or tool != "npm"):
            script = _scripts(cwd).get(name, "")
            inner = _script_runner(script)
            if inner:
                sep = [] if tool == "yarn" else ["--"]
                needs_run = inner == "vitest" and " run" not in f" {script} " and "--run" not in script
                extra = ["--run"] if needs_run else []
                return Prepared(
                    argv + sep + extra + runner_args(inner, junit),
                    "junit",
                    f"{tool} {name} → {inner}",
                )
    return Prepared(list(argv), "none", tool or "command")


def _scripts(cwd: Path) -> dict[str, str]:
    try:
        data = json.loads((cwd / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return scripts if isinstance(scripts, dict) else {}
