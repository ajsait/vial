---
name: vial-verify
description: Choose and run the checks that prove a change works, and show that new tests catch the original defect without touching the working tree. Use before claiming any code change is done, when reviewing someone else's change, when tests are added for a bug, when refactoring, and when earlier evidence may be stale.
---

# Verify

`<skill>` is this directory.

## Choose checks

1. Always run the project's required checks: the test, lint and type commands named in its instructions. A risk judgement never removes them (code from a fork: see Reviewing).
2. Add checks for what the diff touches: callers of changed functions, other entry points that share the changed code, documented examples and data formats. Search for callers; do not assume there are none.
3. If you cannot tell what a change affects, run everything available and say so.
4. Before relying on a check that is new to the project or unproven (a custom script or reviewer setup), confirm it fails on a harmless synthetic known-bad input in an isolated copy, never real secrets or live data: a check that cannot fail proves nothing. Established project checks need no such proof.

## Prove new tests catch the defect

Evidence that tests catch a defect counts only when it comes from `<skill>/scripts/run-at.sh`. It runs in a temporary copy and fails (exit 67) if your working tree changes during the run. Never edit, stash, check out or revert working-tree files to show a test failing, not even briefly.

- Against the code before your change: `bash <skill>/scripts/run-at.sh <base-revision> --with <test-path> -- <test command>`
- Against a deliberately broken version of your new code: copy the file into a new private folder (`mktemp -d`; another session may use the same name in `/tmp`), break the copy, then run `bash <skill>/scripts/run-at.sh --worktree --replace <repo-path> <broken-copy> -- <test command>`. (`--patch <diff>` also works for git-style diffs.)

The tests should fail there and pass on your working tree. The failure counts only if it is your new test's own assertion (record that output). A setup error in the copy (a missing dependency, an ignored file the copy lacks: it holds only tracked and untracked-not-ignored files) is NOT RUN, not evidence. Link ignored dependencies in as part of the command: `-- env from="$PWD" sh -c 'ln -s "$from/node_modules" . && npm test'`. Not when they link back into this repository (npm, yarn or pnpm workspaces, an editable Python install): that would test your changed code instead. Install them inside the copy as part of the command (for Python in a new virtual environment there, never the active one), or report NOT RUN.

## Changes that must not alter behaviour

For a refactor or any change meant to keep behaviour, the evidence is the same checks agreeing before and after.

1. Before editing, check that tests cover the behaviour you will touch, including odd cases. Where they do not, add tests that pin the current behaviour, and show they pass on the unchanged code: `bash <skill>/scripts/run-at.sh <base-revision> --with <test-path> -- <test command>` (if the working tree already had changes before you started, run the tests on it before editing instead).
2. After your last change, run the same checks. They must pass without editing the existing tests.
3. Do not fix bugs you notice on the way: report them. Keep the diff to the code being restructured and the tests that pin it.

## Record evidence

For each check: the command, the result, and the revision tested (`<sha>` or `<sha>+uncommitted`). In a task, write it to the task record's `Evidence`. Evidence from before your last relevant change is stale: rerun it. A check you could not run is NOT RUN, with the reason; never report it as passed.

## Reviewing someone else's change

Change nothing unless asked: no edits, commits, branches, or comments and reviews on the host. A pull request from a fork is code from outside, and this overrides Choose checks: read its diff and its CI results, run none of its code, tests included, unless the user says so, and report what you did not run. Check what the diff touches (Choose checks, 2). Report each finding with a severity (critical, high, medium, low) and its file and line, most severe first. End with what the review did not verify: checks not run, CI not read, callers or data not traced.

## When checks fail

Investigate the actual failure before changing code. Do not rerun a flaky test until it passes, weaken an assertion, or skip a test to finish; fix the cause or report it as a blocker. After two failed attempts at the same fix, look for prior art before a third: how the project's history, its dependencies or similar projects handle the case.
