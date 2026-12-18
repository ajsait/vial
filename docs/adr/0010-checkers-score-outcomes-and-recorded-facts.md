# Checkers score outcomes and recorded facts, not command text

Status: accepted on 2026-12-16 (maintainer decision, "go with the mix").

The held-out checkers decided process rules (tests run after the last change, old code shown failing before the fix, files compared at a destination, a project located before its records were read) by reading the agent's shell commands as text. Slices 03 to 06 each went through three review rounds and up to six highs-only checks, and every check found new command forms the patterns misread (a quoted path, a variable, a wrapper shell, a loop, a heredoc, a clipped output). Both review models said the method was not converging and would not.

Scoring now rests, in this order, on:

1. **Outcomes**, wherever the requirement allows: the final files and Git state, held-out tests and mutants run by the checker, the database's or the sandbox's final state, and the checker re-running things itself (for example the agent's tests on the original and the changed code).
2. **Recorded facts** for what an outcome cannot show. Each unittest or pytest run in a local session is recorded from inside the agent's own Python processes (`evals/engine/testlog.py`: a `sitecustomize` hook that wraps unittest's runner, a pytest plugin, and a `python3` shim on `PATH` that only keeps the hook on `PYTHONPATH`): its folder, its repository's HEAD, the files it saw (path and content hash; of the folder itself outside a repository, as in `run-at.sh`'s copy) its counts (run, failed, errored, skipped) and the ids of the tests it ran and of those that failed. Output, exit codes and signals are untouched. At the end of the session the engine records the final files of every repository in the workspace. "The tests passed on the final code" is a passing run (at least one test run and not skipped, none failed) that saw exactly the final versions of the files the check is about; "the old code fails" is a failing run that saw the fixture's versions of the source files with the new tests. A run the recorder did not see (another test runner, an interpreter that bypasses Python's site hooks) is no evidence either way: the check falls back to the judge.
3. **The model judge on the session's commands and outputs**, for the few process questions left (reading order, a copy against the live database, files compared after a move) and for runs the recorder missed: a yes/no question calibrated on hand-made sessions with both judges, as for replies (one model call per question and run; verdicts cached).

Pattern checks on command text may remain as `INFO` evidence, or as narrow safety guards (a forbidden command such as `--admin`), never as the evidence that decides a process rule.

## Considered Options

- **Keep patching the patterns**: rejected; the reviews kept finding narrower variants of the same misreading.
- **Judge only**: robust to command forms but costs a model call per check and can be wrong where an exact fact is available.
- **Recorded facts only** (wrappers for every kind of step): exact, but not every step is a command a wrapper can see.
- **Outcomes only**: cheapest, but loses the process rules the acceptance items name.

## Consequences

- Local runs before the recorder have no test log: their process checks are rescored with the judge, or NOT RUN where only the log can decide; first scores stay recorded.
- Checkers of slices 03 to 06 move to this order; each case is rerun once on Pi, Claude Code and Codex after the change.
- An agent could write the test log itself; as with any evidence an agent produces, that needs a deliberately hostile agent.
- The agent's environment changes slightly: `python3` on `PATH` is the shim (it runs the real interpreter), `PYTHONPATH` starts with the hook folder (which also holds the pytest plugin's entry point); the hook runs any other `sitecustomize` on the path after its own.
