# Contributing to sandtest

Thanks for helping. The most useful contribution is a **public project where sandtest gets it wrong**: a test blamed on the wrong condition, a sandbox-only failure it missed, or a test runner it doesn't understand. Open an issue with the repo, the commit and the output of `sandtest --format json`.

## Set up

```bash
git clone https://github.com/victorbarrera1/sandtest
cd sandtest
python -m venv .venv && . .venv/bin/activate
pip install -e . pytest ruff
python -m pytest -q
```

On Ubuntu 24.04 and later, unprivileged user namespaces are restricted by AppArmor. The network tests skip themselves unless you allow them: `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`.

## Branches

The project uses git flow:

- `main` holds released versions only, each with a tag (`v0.1.0`).
- `develop` is where work comes together.
- Start new work on `feature/<short-name>` from `develop`, and open the pull request against `develop`.
- Bug fixes for a release go on `fix/<short-name>`.
- Releases are cut on `release/<version>`, merged into `main` and tagged, then merged back into `develop`.

Merges use `git merge --no-ff` so each feature stays visible in the history.

## Commits

Small commits, one topic each, in the form `type(scope): description`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Keep each commit green: tests and `ruff check` pass.

## Rules for the code

- No runtime dependencies. Standard library only, Python 3.10+.
- Never need root and never change the machine. Conditions are applied per run, through the environment or a namespace.
- A wrong blame is worse than a miss. If a test is reported under a condition, it must have passed in the baseline and failed twice under that condition. Every wrong attribution you fix gets a test.

## Before you open a pull request

```bash
ruff format src tests scripts
ruff check src tests scripts
python -m pytest -q
```

If you change the output, regenerate the demo with `pip install pillow && python scripts/demo_gif.py`.
