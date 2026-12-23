---
name: vial-onboard
description: Register a project in the Agent Vault so fresh sessions can find its knowledge and tasks, or bootstrap a new project from an empty repository. Use when the task locator reports a checkout is not onboarded and the user agrees, or when starting a project from scratch.
---

# Onboard

`<skill>` is this directory. Registration writes only to the Agent Vault.

## Existing project

1. Discover, read-only: the repo's own instructions (`AGENTS.md`, `CLAUDE.md`, `README`, contributing guides), how it builds and tests (package manifests, Makefile, CI config), existing agent skills, and any project policy on approvals.
2. Run `bash <skill>/../vial-task/scripts/locate.sh <vault>` from the checkout if you have not yet. If it listed a `moved?` project, ask whether this checkout is that project first (see "Moved or re-cloned repository"). Otherwise, with the user's yes, run `bash <skill>/scripts/onboard.sh <vault> [--id <name>]` from the checkout. It is safe to rerun. Exit 13 means the checkout's path belongs to a project whose identity is unconfirmed: follow the `vial-task` skill's exit 5 first. Exit 4 means the name belongs to another repository, shown in the message: if that repository no longer exists and this checkout is the same project moved or re-cloned, ask the user and, with their yes, run `onboard.sh <vault> --rebind <id>` so the project keeps its tasks and knowledge; otherwise pick a distinct `--id` and tell the user. Exit 8 means several projects already claim the checkout: show them and ask which is right. A previously offboarded project of this checkout is reactivated, never duplicated.
3. Fill the new `<vault>/<id>/CONTEXT.md`: replace the description placeholder, and route to where things already live, such as the repo file that documents build and test commands. If the commands are documented nowhere, record the exact ones you found in `<vault>/<id>/commands.md`, say how you confirmed them, and route to it. Record the delivery requirements you found (required checks, reviews, approvals) in `<vault>/<id>/policy.md` and route to it from `CONTEXT.md`. A policy can only add requirements, never remove one; the user's no-CI answer below is the one exception. If you found no CI, ask the user once whether the project has any; if they say it has none, record their answer in `policy.md` in their own words with the date (`CI: none (user, <date>: "<their words>")`), never your own conclusion. If you found workflow files, name them and ask whether anything checks pull requests, in those files or outside them. Only if the user says that nothing does, record that `CI: none` line, and next to it the paths (`Not pull request checks: <paths> (user, <date>: "<their words>")`). While the host shows no other sign of CI, `vial-deliver` takes that record as their answer instead of asking again; it never authorises a merge.
4. Run the project's test command once if it is cheap and safe; otherwise mark it NOT RUN. Confirm `bash <skill>/../vial-task/scripts/locate.sh <vault>` now finds the project.
5. After registration, check the [shared instructions](#shared-project-instructions) and offer any missing setup as a separate edit. Don't offer or edit if the user declined or forbade repository changes. Only explicit permission for this edit counts, not registration or general autonomy. No answer leaves the project registered and its files untouched.

## New project from an empty repository

Agree the smallest useful scope first, using the `vial-spec` skill for anything beyond a trivial start. Ask which language, runtime and tools the user wants; do not choose for them, and do not add tools beyond what the first working version needs. When proposing scope, include both shared instruction files.

Once scope is agreed, build a runnable skeleton with one real test, a documented test command and the [shared instructions](#shared-project-instructions). `AGENTS.md` and `CLAUDE.md` are standard setup even for a minimal or single-feature project. Small scope alone is no reason to ask again. Respect file limits and opt-outs. If permission to add the files is genuinely unclear, ask before adding them. Verify the project, then register it using steps 1–4 above. If the user wants it on GitHub and the repository there is still empty, `vial-deliver` step 2 covers the first push.

## Shared project instructions

Run `bash <skill>/scripts/onboard.sh inspect-instructions` from the checkout before offering setup and again before acting on permission. It only reads. **`conflict`, any error or uncertainty stops the whole setup.** Explain why. Don't offer or change either file, even a missing one. Registration stands.

Use the result at the repository root, regardless of installer. It isn't permission:

- `ready`: nothing to add.
- `create-agents`: add only `AGENTS.md` with confirmed project guidance such as the test command or a link to it. Never copy Claude-specific rules.
- `add-import`: create `CLAUDE.md` with just `@AGENTS.md` on its own line, or append that line on a fresh line without changing existing text.
- `create-both`: add the guidance and import as above.

Never duplicate an existing import or edit `.claude/CLAUDE.md` or `CLAUDE.local.md`. If the check reports `import: CLAUDE.local.md`, check Git tracking and explain that an untracked file won't reach teammates. After edits, verify `ready` and that all previous text is intact.

## Moved or re-cloned repository

When the locator reports `moved?` for a project whose recorded repository no longer exists, ask the user whether this checkout is that project. With their yes: `bash <skill>/scripts/onboard.sh <vault> --rebind <id>`. Rebinding an offboarded project also reactivates it; say so when you ask. Exit 9 means the recorded repository still exists: this checkout is a second clone, so onboard it under its own `--id` instead. Exit 11 means this checkout already belongs to another project: show it to the user rather than rebinding. Exit 12 means this checkout's history does not contain the project's first commit: if the message says shallow clone, run `git fetch --unshallow` (with the user's yes) and retry; otherwise it is a different repository, so onboard it as its own project. Exit 13 means the checkout's path belongs to a project whose identity is unconfirmed: follow the `vial-task` skill's exit 5.

## Offboarding

Only on the user's request: `bash <skill>/scripts/onboard.sh <vault> --offboard <id>`. It marks the project offboarded (the locator stops matching it) and keeps all of its knowledge, tasks and history; nothing is deleted. Onboarding the same checkout later reactivates it. Never delete or move vault project folders yourself; if the user wants knowledge removed, that is their decision and action.
