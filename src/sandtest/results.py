"""Read per-test results from JUnit XML and `go test -json`."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

PASSED, FAILED, SKIPPED = "passed", "failed", "skipped"


@dataclass
class TestResult:
    id: str
    outcome: str
    message: str = ""


def _message(node: ET.Element) -> str:
    text = (node.get("message") or "").strip()
    body = (node.text or "").strip()
    return "\n".join(part for part in (text, body) if part)


def parse_junit(path: Path) -> dict[str, TestResult]:
    """Parse one JUnit XML file. Test ids are `classname::name` (or just `name`)."""
    results: dict[str, TestResult] = {}
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return results
    for case in root.iter("testcase"):
        name = case.get("name") or ""
        cls = case.get("classname") or case.get("file") or ""
        test_id = f"{cls}::{name}" if cls else name
        outcome, message = PASSED, ""
        for child in case:
            tag = child.tag.lower()
            if tag in ("failure", "error"):
                outcome, message = FAILED, _message(child)
                break
            if tag == "skipped":
                outcome = SKIPPED
        # Some reporters repeat a test id (parametrised names); keep the worst outcome.
        prev = results.get(test_id)
        if prev and prev.outcome == FAILED:
            continue
        results[test_id] = TestResult(test_id, outcome, message)
    return results


def parse_go_json(stream: str) -> dict[str, TestResult]:
    """Parse the output of `go test -json`. Ids are `package::TestName`."""
    results: dict[str, TestResult] = {}
    output: dict[str, list[str]] = {}
    for line in stream.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        test = event.get("Test")
        if not test:
            continue
        test_id = f"{event.get('Package', '')}::{test}"
        action = event.get("Action")
        if action == "output":
            output.setdefault(test_id, []).append(event.get("Output", ""))
        elif action in ("pass", "fail", "skip"):
            outcome = {"pass": PASSED, "fail": FAILED, "skip": SKIPPED}[action]
            message = ""
            if outcome == FAILED:
                lines = [o.rstrip() for o in output.get(test_id, []) if not o.startswith(("=== ", "--- "))]
                message = "\n".join(line for line in lines if line.strip())
            results[test_id] = TestResult(test_id, outcome, message)
    return results
