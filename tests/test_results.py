from sandtest.results import FAILED, PASSED, SKIPPED, parse_go_json, parse_junit

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="4">
  <testcase classname="tests.test_api" name="test_ok" time="0.01"/>
  <testcase classname="tests.test_api" name="test_net" time="0.02">
    <failure message="URLError: &lt;urlopen error [Errno -3] Temporary failure in name resolution&gt;">trace</failure>
  </testcase>
  <testcase classname="tests.test_api" name="test_skip"><skipped message="no db"/></testcase>
  <testcase classname="tests.test_api" name="test_err"><error message="boom"/></testcase>
</testsuite></testsuites>
"""


def test_parse_junit(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(JUNIT, encoding="utf-8")
    res = parse_junit(path)
    assert res["tests.test_api::test_ok"].outcome == PASSED
    assert res["tests.test_api::test_net"].outcome == FAILED
    assert "name resolution" in res["tests.test_api::test_net"].message
    assert res["tests.test_api::test_skip"].outcome == SKIPPED
    assert res["tests.test_api::test_err"].outcome == FAILED


def test_parse_junit_missing_or_broken(tmp_path):
    assert parse_junit(tmp_path / "nope.xml") == {}
    bad = tmp_path / "bad.xml"
    bad.write_text("<testsuite", encoding="utf-8")
    assert parse_junit(bad) == {}


def test_parse_junit_keeps_failure_for_repeated_ids(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(
        '<testsuite><testcase name="t"><failure message="x"/></testcase><testcase name="t"/></testsuite>',
        encoding="utf-8",
    )
    assert parse_junit(path)["t"].outcome == FAILED


GO = "\n".join(
    [
        '{"Action":"run","Package":"ex/api","Test":"TestOK"}',
        '{"Action":"pass","Package":"ex/api","Test":"TestOK"}',
        '{"Action":"run","Package":"ex/api","Test":"TestNet"}',
        '{"Action":"output","Package":"ex/api","Test":"TestNet","Output":"=== RUN   TestNet\\n"}',
        '{"Action":"output","Package":"ex/api","Test":"TestNet",'
        '"Output":"    api_test.go:9: dial tcp: lookup example.com: no such host\\n"}',
        '{"Action":"fail","Package":"ex/api","Test":"TestNet"}',
        '{"Action":"skip","Package":"ex/api","Test":"TestSkip"}',
        "not json",
        '{"Action":"fail","Package":"ex/api"}',
    ]
)


def test_parse_go_json():
    res = parse_go_json(GO)
    assert res["ex/api::TestOK"].outcome == PASSED
    assert res["ex/api::TestNet"].outcome == FAILED
    assert "no such host" in res["ex/api::TestNet"].message
    assert "=== RUN" not in res["ex/api::TestNet"].message
    assert res["ex/api::TestSkip"].outcome == SKIPPED
    assert len(res) == 3
