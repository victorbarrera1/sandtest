import sys

import pytest

from sandtest import conditions as c


def test_tz_picks_utc_or_far_zone(tmp_path):
    assert c.plan("tz", {"TZ": "America/Santiago"}, tmp_path).env["TZ"] == "UTC"
    assert c.plan("tz", {"TZ": "UTC"}, tmp_path).env["TZ"] == "Pacific/Kiritimati"


def test_locale(tmp_path):
    env = c.plan("locale", {"LANG": "es_CL.UTF-8", "LC_TIME": "es_CL.UTF-8"}, tmp_path).env
    assert env["LANG"] == "C" and env["LC_ALL"] == "C" and "LC_TIME" not in env


def test_home_is_empty_and_git_global_points_there(tmp_path):
    fake = tmp_path / "fake"
    p = c.plan("home", {"HOME": str(tmp_path / "real")}, fake)
    assert p.env["HOME"] == str(fake)
    assert p.env["GIT_CONFIG_GLOBAL"].startswith(str(fake))
    assert list(fake.iterdir()) == []


def test_env_keeps_only_basics(tmp_path):
    base = {
        "PATH": "/bin",
        "HOME": "/h",
        "OPENAI_API_KEY": "sk-x",
        "DATABASE_URL": "pg://",
        "MY_FLAG": "1",
    }
    p = c.plan("env", base, tmp_path, keep_env={"MY_FLAG"})
    assert p.env == {"PATH": "/bin", "HOME": "/h", "MY_FLAG": "1"}
    assert "2 variables removed" in p.note


def test_unknown_condition(tmp_path):
    with pytest.raises(ValueError):
        c.plan("gpu", {}, tmp_path)


@pytest.mark.skipif(sys.platform != "linux", reason="namespaces are Linux-only")
def test_network_plan_linux(tmp_path):
    from sandtest.isolate import Unsupported, linux_unshare

    if not linux_unshare():
        with pytest.raises(Unsupported):
            c.plan("network", {}, tmp_path)
    else:
        p = c.plan("network", {}, tmp_path)
        assert "--net" in p.wrapper
