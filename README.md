# sandtest

**Your tests pass on your laptop. Then a coding agent runs them in a sandbox with no network, in UTC, with an empty HOME, and five of them fail. The agent spends twenty turns "fixing" code that was never broken.**

sandtest runs your test suite the way an agent's sandbox will, one condition at a time, and tells you exactly which tests break under which condition, and why.

[![ci](https://github.com/victorbarrera1/sandtest/actions/workflows/ci.yml/badge.svg)](https://github.com/victorbarrera1/sandtest/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)

![sandtest finding tests that break without network, in another time zone, with an empty HOME and with a clean environment](docs/demo.gif)

```bash
uvx --from git+https://github.com/victorbarrera1/sandtest sandtest
```

Run it at the root of a project. It finds your test command (pytest, `go test`, `npm test`, `node --test`, vitest) or takes one after `--`. No config, no API keys. Standard library only.

## Why

Cloud and sandboxed coding agents don't run your tests on your machine:

- **Codex cloud** blocks internet access during the agent phase by default; only the setup script gets it ([docs](https://learn.chatgpt.com/docs/cloud/internet-access)).
- **Claude Code's Bash sandbox** sends network traffic through a proxy that checks each host against your allowed list, which starts empty ([docs](https://code.claude.com/docs/en/sandbox-reference)).
- **Agents in containers, VMs and CI runners** start from a fresh image: UTC, a new HOME without your `~/.gitconfig`, and none of the variables you exported in your shell.

A test that quietly depends on any of these fails there and nowhere else. A person learns to ignore it. An agent doesn't: it reads the failure as something its change broke and starts editing code, mocking things out or, worse, weakening the test. sandtest finds those tests before the agent does, so you can fix them or tell the agent about them in `AGENTS.md`.

## What it checks

Each condition runs on its own on top of a normal baseline run. A test counts only if it **passed in the baseline and failed under that one condition**, and failed again on a second run, so flaky tests are kept out of the report.

| Condition | What changes | Typical culprits |
|---|---|---|
| `network` | No network; **localhost still works** | Tests that call real APIs, download fixtures, resolve DNS |
| `tz` | `TZ=UTC` (or UTC+14 if you already run in UTC) | `datetime.now()` compared with a hard-coded hour, "today" off by one |
| `locale` | `LANG=C`, `LC_ALL=C` | Number and date formatting, sorting with accents, file encodings |
| `home` | An empty `HOME` and global git config | Tests that commit with git, read `~/.npmrc`, `~/.aws`, `~/.netrc`, caches |
| `env` | Only basic variables kept (`PATH`, `HOME`, toolchain paths) | `KeyError: 'API_URL'`, `DATABASE_URL is not set`, tokens from your shell |

It explains each failure in a few words when it can: `reaches api.github.com`, `needs $STRIPE_SECRET_KEY`, `git has no user.name/user.email`. Otherwise it shows the first line of the failure.

## Usage

```bash
sandtest                                   # find the test command and check every condition
sandtest -- pytest -q tests/unit           # any command after --
sandtest --only network,env -- go test ./...
sandtest --skip home --timeout 600 -- npm test
sandtest --format markdown -- pytest >> AGENTS.md   # tell your agent which tests to expect failing
sandtest --format json -- pytest           # for scripts and dashboards
sandtest --keep-env DATABASE_URL -- pytest # a variable the clean environment should keep
sandtest --exit-zero -- pytest             # report only, never fail
```

Exit codes: `0` nothing breaks, `1` some tests break under a condition, `2` the baseline could not run or no test passed in it.

### Per-test results

sandtest asks the runner for a report it can read, without changing what runs:

| Runner | How |
|---|---|
| pytest (`pytest`, `python -m pytest`, `uv run pytest`, `poetry run pytest`) | `--junitxml` |
| vitest | junit reporter, and `--run` so it never waits in watch mode |
| `node --test` | junit reporter next to the normal one |
| `go test` | `-json` |
| `npm test`, `pnpm test`, `yarn test`, `bun test` | looks up the script in `package.json` and does the above |
| anything else | put `{junit}` where your command takes a JUnit output path, for example `sandtest -- ./gradlew test -Djunit.out={junit}` |

When no per-test report is available, sandtest compares the exit code of the whole suite instead and says so.

### In CI

```yaml
- name: Tests that only pass on a developer machine
  run: pipx run --spec git+https://github.com/victorbarrera1/sandtest sandtest --format markdown -- pytest -q >> "$GITHUB_STEP_SUMMARY"
```

## How the network is cut

- **Linux:** an unprivileged user and network namespace (`unshare --user --net`), with the loopback interface brought up so servers on `127.0.0.1` keep working. If that run fails a test, sandtest re-runs it in a user namespace *with* network to rule out effects of running as uid 0 inside the namespace; those show up separately.
- **macOS:** `sandbox-exec` with a profile that denies outbound connections except to localhost.
- **Windows:** the `network` condition is skipped. The `tz` condition is unreliable there because many runtimes ignore IANA names in `TZ`.

sandtest never needs root and never changes your system.

## Limits

- It runs your whole suite once per condition, plus a confirmation run when something breaks. Use `--only` on a slow suite, or `--no-confirm` if you trust it.
- It finds tests that depend on the machine; it doesn't fix them. The report tells you which test and why, which is usually enough to add a mock, a fixture or a skip marker.
- Shared state between runs (a database, a port, files the tests write) can make a later run fail for reasons that have nothing to do with the condition. The confirmation run catches most of it.

## Related tools

- [pytest-socket](https://github.com/miketheman/pytest-socket) blocks network access in pytest; sandtest works with any runner and checks more than the network.
- [unfaked](https://pypi.org/project/unfaked/) checks whether an agent's change made tests pass honestly. sandtest is about the other direction: tests that fail for reasons unrelated to the change.

## Contributing

Bug reports with a public repository where sandtest gets it wrong are the most useful thing you can send. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
