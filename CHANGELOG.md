# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-21

### Fixed

- The test for the `home` condition now passes on macOS, where git makes up an email address from the computer's name when none is configured.

## [0.1.0] - 2026-12-21

### Added

- Five sandbox conditions, each run on its own against a baseline: `network`, `tz`, `locale`, `home` and `env`.
- Network cut with an unprivileged network namespace on Linux (loopback kept up) and `sandbox-exec` on macOS, plus a control run that tells network failures apart from running as uid 0.
- Per-test results from pytest, vitest, `node --test`, `go test -json` and `npm`/`pnpm`/`yarn`/`bun` scripts that use them, or any runner through a `{junit}` placeholder. Whole-suite comparison when no per-test report exists.
- Confirmation re-run so flaky tests are listed apart and not blamed on a condition.
- Short reasons for failures: hosts reached, missing environment variables, missing git identity and other files from HOME.
- Text, Markdown (for `AGENTS.md` or a CI summary) and JSON reports.
- Finds the test command on its own for pytest, Go and JavaScript projects.
