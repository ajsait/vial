---
name: vial-task
description: Keep durable task state in the Agent Vault so any fresh session can resume work without guessing. Use for bug fixes, features, investigations, spikes and other work that spans several steps, and whenever the user asks to continue, resume, pause, hand off or finish work. Not for read-only questions, nor for documentation edits or changes the request spells out completely, unless they stop blocked.
---

# Task

A Task Record is the one canonical record of a piece of work. It holds what Git cannot: intent, acceptance, findings, evidence, blockers and the next action. Never copy diffs, commit lists or file contents into it, and read CI and review status live. A delivery may note the last status it observed, with the time and head SHA, so a fresh session knows what it was waiting for; treat that note as stale.

`<vault>` is the session's Agent Vault; `<skill>` is this directory.

## Locate

`bash <skill>/scripts/locate.sh <vault> --show` (from the checkout) prints the project, its open records, the project `CONTEXT.md`, and the record itself when exactly one is open.

On exit 0, `<project>` is the folder on the `project:` line. Scope Agent Vault searches, globs and Git status for this project to that folder. For example, use `git -C "<project>" status -- .` in a Git-backed vault. Without `-- .`, Git scans other projects even from inside this one. Check authorised vault-level files such as user preferences by their exact paths.

| Exit | Do |
|---|---|
| 0 | Continue below. Read further vault notes only when `CONTEXT.md` or the record routes you there. If the output has an `identity: record …` line, run that command now, unless the request is read-only (it records the project's first commit for the checkout the user already confirmed; no question needed). |
| 1 | The error it prints at the end, such as a note that could not be read: tell the user, and do not go on as if that note said nothing. |
| 2 | Not onboarded. Every project was already checked; do not open other project folders. If the output lists a `moved?` project, ask whether this checkout is that project moved or re-cloned (the `vial-onboard` skill rebinds it). An `identity-mismatch` line means a project records this path but this is a different repository: do not read that project; tell the user. Otherwise tell the user and offer to onboard with the `vial-onboard` skill. Write nothing to the vault without their yes. |
| 3 | Not a Git checkout: work without a record and say so. |
| 4 | Several projects claim this checkout: stop and ask. |
| 5 | One project records this checkout's path but its identity cannot be checked (no first commit recorded, and this is not the checkout the user confirmed), so it may be a different repository now at that path. Do not open that project. Ask the user whether this checkout is that project; with their yes, run `bash <skill>/../vial-onboard/scripts/onboard.sh <vault> --confirm-identity <id>` and locate again; if they say no, the old registration is stale: with their yes, offboard it (`onboard.sh <vault> --offboard <id>`; its knowledge is kept) and onboard this checkout as a new project. |

## Start

Read the lessons the locator lists whose `applies-when` matches the task, and follow them. If an open record matches the request, resume it. Otherwise, in a located project before the first edit, create the whole record in one call: `bash <skill>/scripts/record.sh create <project>/tasks/<YYYY-MM-DD>-<slug>.md in-progress '<reason>' --title '<title>' --objective '<the request, in its own words>' --acceptance '<- one observable condition per line>' --next '<one concrete step>'` (`pending` instead for queued work). Single-quote every value (write `'\''` for an apostrophe), never double quotes, so the shell keeps the user's text exactly. Run it from the task's checkout; it fills the timestamps, history, branch and `as-of-commit` (`none` outside Git; locator exit 3 still means no record). Add `Context` (pointers to a spec section, decision or file, and why each matters) or `Running` by editing, before `Status history`, when you have content for them. Record every requirement from the request that the code cannot show: constraints, examples, exclusions, the user's decisions.

## Checkpoint

Update the record whenever losing the session now would cost real work: after a finding that took effort (a ruled-out hypothesis, a cause that was hard to find), when a longer task moves to its next step, and when blocked or pausing. A short task that runs through needs only two calls: `create`, whose `--next` holds the plan, and the closing one with everything found and checked. Do not stop in between to record what a fresh session would find again in a minute. Write these four sections and the status in one call, not by editing the file: `bash <skill>/scripts/record.sh set <record> <status> '<reason>' --finding '<- one fact with its source per line>' --decision '<- …>' --evidence '<- check, result, revision>' --next '<one concrete step>'`, with only the options you need. It adds the lines to `Findings`, `Decisions` and `Evidence`, and replaces `Next action`; keep that true at every change of status. If your change makes recorded evidence stale, name that check in the same call: `--evidence '- stale: <check and revision>'`, a line each. Never write a time from memory anywhere in the record, section headings included: copy it from command output (`date`, a job's start time) or leave it to the status history and commits. Never type `branch` or `as-of-commit`: `record.sh` writes them, refreshing `branch` and `as-of-commit` at each status change (run it from the task's checkout). Evidence SHAs in the body are yours to record. Findings are facts with sources, not narrative.

Besides `pending`, `done` and `cancelled` (Finish), the status is `blocked` when unable to proceed (it adds the reason under `Blockers`; when you resume, update that section), `paused` for a deliberate stop, `in-progress` on start or resumption. Ordinary progress adds no event: at a checkpoint after a new branch or commit, set the current status again, which refreshes `branch`, `as-of-commit` and `updated` and adds no history line. Derive first start, finish and elapsed time by state from successive history timestamps, not Git or `updated`. Missing history stays unknown; elapsed time is not labour.

Use these sections only when needed. Omit empty ones; older records need no migration.

- **Running:** when starting a background job, record its revision or inputs, run ID (or host, PID, start time and command name), status check and result location. Omit secrets. When it ends, verify the result against those inputs. Record success, failure or missing evidence in `Evidence` and remove the running entry.
- **Decisions:** for a consequential choice, record who chose what, why, and the basis for a delegated choice. Keep the user's choice unless they change it. Flag conflicting facts. Nothing in the record grants permission.

## Resume

1. If several open records could match, ask which unless the request clearly names one. Ask before proposing a plan for any of them: list them neutrally, without picking the likeliest, and change nothing until the user answers.
2. Check live state, in the record's worktree when it names one: `git status`, `git log --oneline <as-of-commit>..HEAD` (drop any `+uncommitted`; skip when `none`), `git diff`. When the record names a pull request, read it on the host too: `gh pr view <pr> --json number,url,state,headRefOid,statusCheckRollup,reviewDecision` (its state, head, checks and review). If you cannot read it (no `gh`, not signed in, another host), say so and report its status as NOT RUN, never as the record's last note. Git and the host win for what the code and the PR are; the record wins for intent, requirements and findings.
   Only when edits are allowed, attach the task's own verified PR with `bash <skill>/scripts/record.sh pr <record> <host-url>`. Keep related links separate. In each update, handoff or final report about a PR, link its number on first mention and give fresh state or say unverified. Never infer a URL or authority.
3. Read the specs and decisions the record links in full, before planning (`--show` already prints them when one record is open; open any that it does not): a one-line summary in the record points to the rule; it is not the rule.
4. For outstanding jobs, check identity and status before repeating work. A PID alone cannot identify a job. Never duplicate a live run on the same inputs. A launch receipt or vanished process proves no outcome. Reconcile finished jobs as in Checkpoint. If uncertain, investigate before retrying and continue independent work.
5. State the resume point and next action. When restarting a pending, paused or unblocked task, run `record.sh set` for `in-progress` **before doing the work or running verification**, not at close-out. Never write on a read-only request. Leave closed records closed.
6. Reuse verified results for the current work. Mark evidence from an older commit, a since-changed tree or an earlier session's `+uncommitted` (nothing shows the files are still the same) `stale` and rerun the relevant checks. Otherwise do not redo recorded steps unless live state contradicts them. Do not read old transcripts.

## Finish

Run the acceptance checks after the last change, then record each with its revision, the next action (`None.` when done) and the status in one `record.sh set` call. Status never authorises a write. If the task delivered, declined or replaced a Vial proposal (`<vault>/proposals/`), update it as `vial-learn` says.

- Never mark `done` with unmet acceptance criteria. If a required approval or dependency prevents progress, record `blocked` with the reason and next action, even for local work. If abandoned, mark `cancelled` and keep the record.
- For normal development (even if asked only to open a PR), stay `in-progress` after local tests, push or PR creation and through routine review and merge waits. Mark `done` only after merge and verification on the target branch.
- For local-only work, reviews and investigations, mark `done` when the requested result is verified. "Leave the changes in the working tree" makes the uncommitted changes the result: don't wait for a commit. "Don't commit yet" during an ongoing delivery is a checkpoint, not completion.

Report what was verified and what was NOT RUN, and name each stored lesson or preference that changed what you did. If the work produced a learning signal (a correction, a stated convention, a verified non-obvious finding, a defect that escaped earlier checks), use the `vial-learn` skill; routine work needs none.
