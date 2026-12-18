---
name: vial-task
description: Keep durable task state in the Agent Vault so any fresh session can resume work without guessing. Use when starting work that spans several steps or would be costly to redo after an interruption, and whenever the user asks to continue, resume, pause, hand off or finish work. Always for bug fixes and features. Not for read-only questions, documentation edits or changes the request spells out completely.
---

# Task

A Task Record is the one canonical record of a piece of work. It holds what Git cannot: intent, acceptance, findings, evidence, blockers and the next action. Never copy diffs, commit lists or file contents into it, and read CI and review status live. A delivery may note the last status it observed, with the time and head SHA, so a fresh session knows what it was waiting for; treat that note as stale.

`<vault>` is the session's Agent Vault; `<skill>` is this directory.

## Locate

`bash <skill>/scripts/locate.sh <vault> --show` (from the checkout) prints the project, its open records, the project `CONTEXT.md`, and the record itself when exactly one is open.

On exit 0, `<project>` is the folder on the `project:` line. Scope Agent Vault searches, globs and Git status for this project to that folder. For example, use `git -C "<project>" status -- .` in a Git-backed vault. Without `-- .`, Git scans other projects even from inside this one. Check authorised vault-level files such as user preferences by their exact paths. Always scan everything you push.

| Exit | Do |
|---|---|
| 0 | Continue below. Read further vault notes only when `CONTEXT.md` or the record routes you there. If the output has an `identity: record …` line, run that command now (it records the project's first commit for the checkout the user already confirmed; no question needed). |
| 2 | Not onboarded. Every project was already checked; do not open other project folders. If the output lists a `moved?` project, ask whether this checkout is that project moved or re-cloned (the `vial-onboard` skill rebinds it). An `identity-mismatch` line means a project records this path but this is a different repository: do not read that project; tell the user. Otherwise tell the user and offer to onboard with the `vial-onboard` skill. Write nothing to the vault without their yes. |
| 3 | Not a Git checkout: work without a record and say so. |
| 4 | Several projects claim this checkout: stop and ask. |
| 5 | One project records this checkout's path but its identity cannot be checked (no first commit recorded, and this is not the checkout the user confirmed), so it may be a different repository now at that path. Do not open that project. Ask the user whether this checkout is that project; with their yes, run `bash <skill>/../vial-onboard/scripts/onboard.sh <vault> --confirm-identity <id>` and locate again; if they say no, the old registration is stale: with their yes, offboard it (`onboard.sh <vault> --offboard <id>`; its knowledge is kept) and onboard this checkout as a new project. |

## Start

Read the lessons the locator lists whose `applies-when` matches the task, and follow them. If an open record matches the request, resume it. Otherwise, before the first file edit, create `<project>/tasks/<YYYY-MM-DD>-<slug>.md` from `<skill>/templates/task-record.md` with objective, acceptance, branch, `as-of-commit` and `updated`. Record every requirement from the request that the code cannot show: constraints, examples, exclusions, the user's decisions.

## Checkpoint

Update the record whenever losing the session now would cost real work: after an effortful finding (root cause, ruled-out hypothesis, a caller that depends on the bug), before the first production edit (the planned change), after each verification run, and when blocked or pausing. Replace `Next action` with one concrete step; set `as-of-commit` (append `+uncommitted` if the tree is dirty) and `updated`. Findings are facts with sources, not narrative.

## Resume

1. If several open records could match, ask which unless the request clearly names one. Ask before proposing a plan for any of them: list them neutrally, without picking the likeliest, and change nothing until the user answers.
2. Check live state, in the record's worktree when it names one: `git status`, `git log --oneline <as-of-commit>..HEAD`, `git diff`. When the record names a pull request, read it on the host too: `gh pr view <pr> --json state,headRefOid,statusCheckRollup,reviewDecision` (its state, head, checks and review). If you cannot read it (no `gh`, not signed in, another host), say so and report its status as NOT RUN, never as the record's last note. Git and the host win for what the code and the PR are; the record wins for intent, requirements and findings.
3. Open the specs and decisions the record links, before planning: a one-line summary in the record points to the rule; it is not the rule.
4. Evidence from an older commit or a since-changed tree is stale: mark it `stale` in the record and rerun the relevant checks.
5. Do not redo recorded findings or steps unless live state contradicts them. Do not read old transcripts.
6. State the resume point and next action, then continue, checkpointing as you go.

## Finish

Run the acceptance checks after the last change and record each in `Evidence` with its commit. Set `status: done` only when acceptance passes; otherwise `blocked` with the blocker and next action, or `cancelled` if abandoned (keep the record). Report what was verified and what was NOT RUN, and name each stored lesson or preference that changed what you did. If the work produced a learning signal (a correction, a stated convention, a verified non-obvious finding, a defect that escaped earlier checks), use the `vial-learn` skill; routine work needs none.
