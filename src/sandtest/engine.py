"""Run the baseline and each condition, then compare per-test outcomes."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sandtest import conditions as cond
from sandtest.hints import reason
from sandtest.isolate import Unsupported, control_wrapper
from sandtest.results import FAILED, PASSED, TestResult, parse_go_json, parse_junit
from sandtest.runners import prepare


@dataclass
class Run:
    name: str
    returncode: int | None
    results: dict[str, TestResult]
    reporter: str
    seconds: float
    note: str = ""
    skipped: str = ""
    output: str = ""
    timed_out: bool = False


@dataclass
class Finding:
    test: str
    condition: str
    reason: str
    confirmed: bool = True


@dataclass
class Report:
    command: list[str]
    runner: str
    baseline: Run
    runs: dict[str, Run] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    flaky: list[Finding] = field(default_factory=list)
    uid_sensitive: list[str] = field(default_factory=list)
    suite_level: bool = False

    def by_condition(self) -> dict[str, list[Finding]]:
        out: dict[str, list[Finding]] = {name: [] for name in self.runs}
        for f in self.findings:
            out.setdefault(f.condition, []).append(f)
        return out


def execute(
    name: str,
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    wrapper: list[str],
    timeout: float | None,
    tmp: Path,
    note: str = "",
) -> Run:
    junit = tmp / f"{name}-{time.monotonic_ns()}.xml"
    prepared = prepare(argv, junit, cwd)
    full = wrapper + _resolve(prepared.argv, env)
    start = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            full,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        code, out = proc.returncode, proc.stdout + proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        code = None
        out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
    except FileNotFoundError as exc:
        return Run(
            name,
            127,
            {},
            prepared.reporter,
            0.0,
            note,
            skipped=f"command not found: {exc.filename}",
        )
    seconds = time.monotonic() - start
    if prepared.reporter == "junit":
        results = parse_junit(junit) if junit.exists() else {}
    elif prepared.reporter == "go-json":
        results = parse_go_json(out)
    else:
        results = {}
    run = Run(
        name,
        code,
        results,
        prepared.reporter,
        seconds,
        note,
        output=out,
        timed_out=timed_out,
    )
    run.runner = prepared.runner  # type: ignore[attr-defined]
    return run


def _resolve(argv: list[str], env: dict[str, str]) -> list[str]:
    """Find the program on the run's PATH (needed on Windows for npm.cmd and friends)."""
    found = shutil.which(argv[0], path=env.get("PATH"))
    return [found, *argv[1:]] if found else argv


def failed_tests(base: Run, other: Run) -> dict[str, TestResult]:
    """Tests that passed in the baseline and failed (or vanished) in the other run."""
    out: dict[str, TestResult] = {}
    for test_id, res in base.results.items():
        if res.outcome != PASSED:
            continue
        now = other.results.get(test_id)
        if now is None and other.results:
            continue  # selected differently; not evidence of anything
        if now is None or now.outcome == FAILED:
            out[test_id] = now or TestResult(test_id, FAILED, "")
    return out


def suite_broke(base: Run, other: Run) -> bool:
    return base.returncode == 0 and other.returncode not in (0,)


def analyse(
    argv: list[str],
    cwd: Path,
    names: list[str],
    timeout: float | None = None,
    confirm: bool = True,
    keep_env: set[str] | None = None,
    base_env: dict[str, str] | None = None,
    progress: Callable[[str], None] = lambda _msg: None,
) -> Report:
    base_env = base_env if base_env is not None else cond.default_env()
    with tempfile.TemporaryDirectory(prefix="sandtest-") as tmp_name:
        tmp = Path(tmp_name)
        progress("baseline")
        baseline = execute("baseline", argv, cwd, base_env, [], timeout, tmp)
        report = Report(argv, getattr(baseline, "runner", ""), baseline)
        report.suite_level = not baseline.results
        if baseline.skipped:
            return report
        if report.suite_level and baseline.returncode != 0:
            baseline.skipped = (
                f"the test command fails on its own (exit {baseline.returncode}) and gave no per-test results, "
                "so there is nothing to compare"
            )
            return report
        if not report.suite_level and not any(r.outcome == PASSED for r in baseline.results.values()):
            baseline.skipped = "no test passed in the baseline run, so there is nothing to compare"
            return report
        for name in names:
            progress(name)
            try:
                p = cond.plan(name, base_env, tmp / name, keep_env)
            except Unsupported as exc:
                report.runs[name] = Run(name, None, {}, baseline.reporter, 0.0, skipped=str(exc))
                continue
            run = execute(name, argv, cwd, p.env, p.wrapper, timeout, tmp, p.note)
            report.runs[name] = run
            _compare(report, baseline, run, p, argv, cwd, timeout, tmp, confirm, progress)
            for path in p.cleanup:
                cond.remove_tree(path)
        return report


def _compare(report, baseline, run, p, argv, cwd, timeout, tmp, confirm, progress) -> None:
    name = run.name
    if report.suite_level:
        if suite_broke(baseline, run):
            msg = "timed out" if run.timed_out else _tail_reason(name, run.output)
            if confirm:
                progress(f"{name} (confirm)")
                again = execute(name, argv, cwd, p.env, p.wrapper, timeout, tmp, p.note)
                if not suite_broke(baseline, again):
                    report.flaky.append(Finding("(whole suite)", name, msg, False))
                    return
            report.findings.append(Finding("(whole suite)", name, msg))
        return
    broken = failed_tests(baseline, run)
    if not broken:
        return
    if confirm:
        progress(f"{name} (confirm)")
        again = execute(name, argv, cwd, p.env, p.wrapper, timeout, tmp, p.note)
        still = failed_tests(baseline, again) if again.results else broken
        for test_id in sorted(set(broken) - set(still)):
            report.flaky.append(Finding(test_id, name, reason(name, broken[test_id].message), False))
        broken = {k: v for k, v in broken.items() if k in still}
    if name == "network" and broken:
        wrapper = control_wrapper()
        if wrapper:
            progress("network (control)")
            control = execute("control", argv, cwd, p.env, wrapper, timeout, tmp)
            uid = set(failed_tests(baseline, control)) & set(broken)
            report.uid_sensitive.extend(sorted(uid))
            broken = {k: v for k, v in broken.items() if k not in uid}
    for test_id in sorted(broken):
        report.findings.append(Finding(test_id, name, reason(name, broken[test_id].message)))


def _tail_reason(name: str, output: str) -> str:
    lines = [line for line in output.splitlines() if line.strip()]
    tail = "\n".join(lines[-40:])
    return reason(name, tail) or f"exit code changed under {name}"
