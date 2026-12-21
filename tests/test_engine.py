"""End-to-end: a small pytest project whose tests depend on the machine in known ways."""

import os
import shutil
import sys
import textwrap
import urllib.request

import pytest

from sandtest.engine import analyse
from sandtest.isolate import linux_unshare

PROJECT = """
import os, socket, subprocess, threading, time, datetime, urllib.request

def test_pure():
    assert 1 + 1 == 2

def test_offset_is_zero():
    # Written on a machine that happens to run in UTC.
    assert datetime.datetime.now().astimezone().utcoffset().total_seconds() == 0

def test_reads_api_url():
    assert os.environ["DEMO_API_URL"].startswith("https://")

def test_git_commit(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a").write_text("a")
    subprocess.run(["git", "add", "a"], cwd=tmp_path, check=True)
    commit = ["git", "-c", "user.useConfigOnly=true", "commit", "-qm", "x"]
    out = subprocess.run(commit, cwd=tmp_path, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr

def test_localhost_server():
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen()
    port = srv.getsockname()[1]
    threading.Thread(target=lambda: srv.accept()[0].close(), daemon=True).start()
    socket.create_connection(("127.0.0.1", port), timeout=5).close()
"""

NETWORK_TEST = """
def test_fetches_index():
    urllib.request.urlopen("https://pypi.org/simple/pip/", timeout=10).read(10)
"""


def online() -> bool:
    try:
        urllib.request.urlopen("https://pypi.org/simple/pip/", timeout=10).read(10)
        return True
    except Exception:
        return False


@pytest.fixture
def project(tmp_path):
    src = PROJECT + (NETWORK_TEST if online() else "")
    (tmp_path / "test_demo.py").write_text(textwrap.dedent(src), encoding="utf-8")
    home = tmp_path / "realhome"
    home.mkdir()
    (home / ".gitconfig").write_text("[user]\n\tname = Dev\n\temail = dev@example.com\n", encoding="utf-8")
    env = dict(os.environ)
    env.update({"HOME": str(home), "DEMO_API_URL": "https://api.example.com", "TZ": "UTC"})
    env.pop("GIT_CONFIG_GLOBAL", None)
    for var in (
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
        "EMAIL",
    ):
        env.pop(var, None)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return tmp_path, env


def run(project, names, **kw):
    path, env = project
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    return analyse(cmd, path, names, base_env=env, **kw)


def found(report):
    return {(f.test.split("::")[-1], f.condition) for f in report.findings}


def test_tz_env_home(project):
    report = run(project, ["tz", "locale", "home", "env"])
    assert len(report.baseline.results) >= 5
    got = found(report)
    if sys.platform != "win32":  # Windows ignores IANA names in TZ
        assert ("test_offset_is_zero", "tz") in got
    assert ("test_reads_api_url", "env") in got
    assert ("test_git_commit", "home") in got
    assert not any(c == "locale" for _, c in got)
    assert not any(t == "test_pure" for t, _ in got)
    reasons = {f.condition: f.reason for f in report.findings}
    assert reasons["env"] == "needs $DEMO_API_URL"
    assert reasons["home"] == "git has no user.name/user.email"


@pytest.mark.skipif(not (sys.platform == "linux" and linux_unshare()), reason="needs user namespaces")
def test_network_keeps_localhost(project):
    report = run(project, ["network"])
    got = found(report)
    assert ("test_localhost_server", "network") not in got
    if online():
        assert ("test_fetches_index", "network") in got


def test_suite_level_without_junit(tmp_path):
    script = tmp_path / "check.py"
    script.write_text("import os, sys\nsys.exit(0 if os.environ.get('DEMO_TOKEN') else 3)\n")
    env = {**os.environ, "DEMO_TOKEN": "x"}
    report = analyse([sys.executable, str(script)], tmp_path, ["env", "tz"], base_env=env)
    assert report.suite_level
    assert [(f.test, f.condition) for f in report.findings] == [("(whole suite)", "env")]


def test_missing_command(tmp_path):
    report = analyse(["definitely-not-a-command-xyz"], tmp_path, ["tz"])
    assert report.baseline.skipped


def test_failing_suite_without_results_is_not_compared(tmp_path):
    report = analyse([sys.executable, "-c", "raise SystemExit(4)"], tmp_path, ["tz"])
    assert report.baseline.skipped and "exit 4" in report.baseline.skipped
    assert report.runs == {}


def test_nothing_passing_is_not_compared(tmp_path):
    (tmp_path / "test_z.py").write_text("def test_bad():\n    assert False\n")
    report = analyse(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        tmp_path,
        ["tz"],
    )
    assert "no test passed" in report.baseline.skipped


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_node_test_runner(tmp_path):
    (tmp_path / "t.test.mjs").write_text(
        "import test from 'node:test';\nimport assert from 'node:assert';\n"
        "test('pure', () => assert.equal(1 + 1, 2));\n"
        "test('needs token', () => assert.ok(process.env.DEMO_NODE_TOKEN));\n"
        "test('utc offset', () => assert.equal(new Date(0).getTimezoneOffset(), 0));\n"
    )
    env = {**os.environ, "DEMO_NODE_TOKEN": "x", "TZ": "UTC"}
    report = analyse(["node", "--test"], tmp_path, ["env", "tz"], base_env=env)
    assert len(report.baseline.results) == 3
    assert found(report) == {("needs token", "env"), ("utc offset", "tz")}


@pytest.mark.skipif(shutil.which("go") is None, reason="go not installed")
def test_go_test(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n")
    (tmp_path / "demo_test.go").write_text(
        'package demo\n\nimport (\n\t"os"\n\t"testing"\n)\n\n'
        "func TestPure(t *testing.T) {}\n\n"
        'func TestToken(t *testing.T) {\n\tif os.Getenv("DEMO_GO_TOKEN") == "" {\n'
        '\t\tt.Fatal("DEMO_GO_TOKEN is not set")\n\t}\n}\n'
    )
    env = {**os.environ, "DEMO_GO_TOKEN": "x", "GOFLAGS": "-count=1"}
    report = analyse(["go", "test", "./..."], tmp_path, ["env"], base_env=env)
    assert found(report) == {("TestToken", "env")}
    assert report.findings[0].reason == "needs $DEMO_GO_TOKEN"
