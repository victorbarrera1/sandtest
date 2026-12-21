import json
import sys
import textwrap

from sandtest.cli import guess_command, main


def test_guess_command(tmp_path):
    assert guess_command(tmp_path) is None
    (tmp_path / "go.mod").write_text("module x\n")
    assert guess_command(tmp_path) == ["go", "test", "./..."]
    (tmp_path / "go.mod").unlink()
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "vitest"}}))
    (tmp_path / "pnpm-lock.yaml").write_text("")
    assert guess_command(tmp_path) == ["pnpm", "test"]
    (tmp_path / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
    assert guess_command(tmp_path)[-2:] == ["pytest", "-q"]


def project(tmp_path):
    (tmp_path / "test_x.py").write_text(
        textwrap.dedent(
            """
            import os
            def test_ok():
                assert True
            def test_token():
                assert os.environ["SANDTEST_DEMO_TOKEN"]
            """
        )
    )


def test_exit_codes_and_formats(tmp_path, capsys, monkeypatch):
    project(tmp_path)
    monkeypatch.setenv("SANDTEST_DEMO_TOKEN", "abc")
    cmd = [
        "-C",
        str(tmp_path),
        "--only",
        "env",
        "--",
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
    assert main(cmd) == 1
    out = capsys.readouterr().out
    assert "test_token" in out and "needs $SANDTEST_DEMO_TOKEN" in out
    assert main(["--exit-zero", "--format", "json", *cmd]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["findings"][0]["condition"] == "env"
    assert main(["--format", "markdown", *cmd]) == 1
    md = capsys.readouterr().out
    assert md.startswith("## Tests in sandboxed environments") and "SANDTEST_DEMO_TOKEN" in md


def test_clean_suite(tmp_path, capsys):
    (tmp_path / "test_y.py").write_text("def test_ok():\n    assert True\n")
    cmd = [
        "-C",
        str(tmp_path),
        "--only",
        "env,locale",
        "--",
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
    assert main(cmd) == 0
    assert "behave the same" in capsys.readouterr().out


def test_bad_condition(capsys):
    try:
        main(["--only", "gpu"])
    except SystemExit as exc:
        assert exc.code == 2
    assert "unknown condition" in capsys.readouterr().err


def test_no_command(tmp_path, capsys):
    assert main(["-C", str(tmp_path)]) == 2
