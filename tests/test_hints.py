from sandtest.hints import first_line, hosts, reason


def test_network_hosts():
    msg = "HTTPSConnectionPool(host='api.github.com', port=443): Max retries exceeded"
    assert hosts(msg) == ["api.github.com"]
    assert reason("network", "getaddrinfo ENOTFOUND registry.example.org") == "reaches registry.example.org"
    assert reason("network", "fetch failed") == "needs the network"
    assert hosts("connect to http://localhost:8000 failed") == []


def test_env_and_home():
    assert reason("env", "KeyError: 'STRIPE_SECRET_KEY'") == "needs $STRIPE_SECRET_KEY"
    assert reason("env", "Error: DATABASE_URL is not set") == "needs $DATABASE_URL"
    assert reason("home", "*** Please tell me who you are.") == "git has no user.name/user.email"


def test_first_line_skips_traceback():
    msg = 'Traceback (most recent call last):\n  File "x.py", line 1\nAssertionError: 3 != 4'
    assert first_line(msg) == "AssertionError: 3 != 4"
    assert first_line("x" * 300).endswith("…")
