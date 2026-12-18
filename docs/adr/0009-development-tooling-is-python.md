# Development tooling is Python; shipped scripts stay bash

Status: accepted on 2026-12-14 (maintainer decision). Narrows ADR-0008, which also covered the evaluation tooling.

Vial's own development tooling (the evaluation runners, fixture builders, VM helpers, checkers and the repository tests) had grown in two languages: bash for fixtures, runners and the repository tests, Python for the live runner, the log summariser and the checkers. Keeping both meant two sets of idioms and a choice to make for every new script, and several evaluation bugs were shell-shaped (a login shell reordering `PATH`, quoting, environment passing).

The line is now what ships to users:

- **Shipped with Vial** (skill scripts, the session hook, anything a user's agent runs): bash 3.2, as ADR-0008 says. Users need nothing installed.
- **Everything only Vial's developers run** (evaluations, fixtures, VM helpers, checkers, repository tests): Python, as a proper package: small modules with one job each (a few hundred lines at most, never one long file), type hints and docstrings, run with `python3 -m`. Evaluations are themselves tests, so they get no unit tests of their own; the repository tests keep guarding the tooling's safety rules (for example, unattended sessions refused outside the evaluation VM). Standard library only, compatible with Python 3.9 (`/usr/bin/python3` on macOS, on the maintainer's Mac and in the evaluation VM). The repository tests still run the shipped bash scripts; only the test code is Python.
- **One exception (maintainer decision, 2026-12-15):** the setup case's checker (`evals/cases/setup/_check.py`) needs Python 3.11 or later for `tomllib`, to read Codex's `config.toml` with a real parser instead of one we maintain. It runs only on the maintainer's machine when scoring, and re-runs itself with a newer `python3.1x` found on `PATH`. Nothing else may need more than 3.9.

## Considered Options

- **Keep both languages, choosing per script**: the status quo; rejected by the maintainer as too much to maintain and a needless choice each time.
- **Everything in bash**: parsing JSON event logs, comparing behaviour over many inputs and driving GitHub are painful in bash 3.2.
- **A newer Python or third-party packages**: would need installs on both machines; not needed.

## Consequences

- The existing bash tooling is ported in one slice (`.scratch/eval-coverage/issues/12-names-and-catalogue.md`), together with the evaluation renames; each evaluation is rerun once afterwards, and its scores must match.
- New tooling is written in Python from the start.
- Generated test stubs (fake harness binaries) may stay tiny shell scripts where a test needs an executable on `PATH`.
- Held-out checkers stay outside the repository and follow the same style.
