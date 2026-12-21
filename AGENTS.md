# Notes for coding agents

- Python 3.10+, standard library only. No runtime dependencies.
- Run the tests with `python -m pytest -q`. Lint with `ruff check src tests scripts` and `ruff format --check src tests scripts`.
- The network tests need unprivileged user namespaces (Linux) or `sandbox-exec` (macOS). They skip themselves elsewhere; a skip is not a failure.
- Branches: work on `feature/<name>` from `develop`. Commit messages: `type(scope): description`.
- Never make sandtest need root or change the machine. Conditions are applied per run.
