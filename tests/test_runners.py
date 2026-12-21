import json
from pathlib import Path

from sandtest.runners import prepare

J = Path("/tmp/out.xml")


def test_pytest_variants(tmp_path):
    for argv in (
        ["pytest", "-q"],
        ["python", "-m", "pytest"],
        ["python3.12", "-m", "pytest"],
        ["uv", "run", "pytest"],
        ["env", "PYTHONPATH=src", "pytest"],
    ):
        p = prepare(argv, J, tmp_path)
        assert p.reporter == "junit" and p.runner == "pytest"
        assert f"--junitxml={J}" in p.argv
        assert p.argv[: len(argv)] == argv


def test_vitest_adds_run_once(tmp_path):
    p = prepare(["npx", "vitest"], J, tmp_path)
    assert "--run" in p.argv and f"--outputFile.junit={J}" in p.argv
    p = prepare(["npx", "vitest", "run"], J, tmp_path)
    assert "--run" not in p.argv


def test_node_test_runner(tmp_path):
    p = prepare(["node", "--test", "test/"], J, tmp_path)
    assert p.argv[0:2] == ["node", "--test"] and p.argv[-1] == "test/"
    assert f"--test-reporter-destination={J}" in p.argv


def test_go_test(tmp_path):
    p = prepare(["go", "test", "./..."], J, tmp_path)
    assert p.argv == ["go", "test", "-json", "./..."] and p.reporter == "go-json"


def test_npm_script_resolved(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test": "vitest", "unit": "pytest -q"}}))
    p = prepare(["npm", "test"], J, tmp_path)
    assert p.reporter == "junit" and p.argv[:3] == ["npm", "test", "--"] and "--run" in p.argv
    p = prepare(["yarn", "unit"], J, tmp_path)
    assert p.argv[:2] == ["yarn", "unit"] and p.argv[2].startswith("--junitxml")
    p = prepare(["npm", "unit"], J, tmp_path)  # not a script call in npm
    assert p.reporter == "none"


def test_placeholder_and_unknown(tmp_path):
    p = prepare(["./test.sh", "--junit", "{junit}"], J, tmp_path)
    assert p.argv == ["./test.sh", "--junit", str(J)] and p.reporter == "junit"
    p = prepare(["cargo", "test"], J, tmp_path)
    assert p.reporter == "none" and p.argv == ["cargo", "test"]
