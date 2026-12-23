---
name: vial-learn
description: Turn a verified lesson from real work into durable, correctly scoped knowledge in the Agent Vault, correct knowledge that evidence contradicts, and stage proposed changes to Vial's own skills or workflow for approval. Use when the user corrects you or states a lasting convention or preference, when you verify something non-obvious that would be expensive to rediscover, when you fix a defect that escaped earlier checks, when a stored lesson turns out wrong, or when, in real work, one of Vial's own instructions misled you, cost real time or missed a failure, or the project had to work around something Vial lacks, or when the user asks to review or tidy up the Agent Vault's knowledge.
---

# Learn

`<skill>` is this directory; `<vault>` is the Agent Vault. Learning is part of finishing work, not a ritual: most tasks teach nothing worth keeping.

## Is it a lesson?

Keep it only if it is reusable, verified, and not cheaply recoverable from the code or Git. Signals:

- a user correction or a stated convention, rule or preference;
- a non-obvious technique or root cause you verified;
- a recurring mistake or a check that keeps failing;
- a defect that escaped earlier checks, when the gap could recur: once the fix is verified, record why the original evidence missed it (the gap in the tests or review), linked to the change that introduced it;
- a stored lesson or instruction that proved wrong or stale;
- a problem with Vial's own skills or workflow that you hit in this work and can show: an instruction that misled you or cost real time, a gap in Vial the project had to work around, or a failure Vial's own checks missed. Once you have the evidence, stage it as a proposal without waiting to be asked; describe the problem, not the project's private content.

Not lessons: transient environment failures, unconfirmed hypotheses, facts the code already shows, routine progress (that belongs in the task record).

Verify first. A user's statement settles conventions and preferences. A technical claim needs a check you ran. If it cannot be verified, do not save it as a lesson.

## Where it goes

Choose the narrowest scope that fits:

| Kind | Home |
|---|---|
| Fact or convention of this project | `<project>/lessons/<slug>.md` |
| The user's preference for how you work in every project | `<vault>/user/preferences.md`, one short bullet |
| Engineering insight that holds beyond this project | `<vault>/shared/lessons/<slug>.md`, only once you have confirmed it does not depend on this project and the user has approved sharing it; otherwise keep it in the project |
| A change to Vial's own skills or workflow | `<vault>/proposals/<slug>.md`; never edit Vial's skills or instructions yourself |

Never put a lesson in the project repository, a public place, or the user's personal notes. Keep secrets and personal data out of all of them.

## Write

Before adding, look for an existing lesson on the same topic (the locator lists them) and improve it instead. New lessons use `<skill>/templates/lesson.md`:

- `applies-when`: one line that tells a future session when to read it;
- the rule in one or two sentences, why it holds, and the evidence (who said it, or the check and commit).

Proposals use `<skill>/templates/proposal.md`. When the user approves or declines one, or work adopts, partly adopts or replaces it, record it with `bash <skill>/scripts/proposal.sh set <proposal> <status> '<source>'` in the same change: the user's words for `approved` or `declined`; the PR, commit, spec or link for `adopted` or `superseded`; for `"adopted in part"`, also `remaining: ...`. For an older proposal without a Status history, run `proposal.sh migrate <proposal>` first. A closed proposal stays closed: stage a new one. Tell the user what you saved or proposed, and where.

## Correct

When current evidence contradicts a lesson or preference, do not follow it silently and do not delete it. Either fix it in place and add a dated `Corrected` line with the evidence, or set `status: superseded`, add `superseded-by`, and write the replacement. Only the user can change their own preferences: ask before editing them.

## Verify the save

Wait for the write to finish before checking: a parallel lookup can find the old lesson. For each new or corrected active lesson, including a replacement, run `bash <skill>/../vial-task/scripts/locate.sh <vault> --check-lesson <lesson-path>` from the project checkout. Confirm it lists that file with the intended trigger. If not, fix your entry and recheck or report the gap instead of claiming success.

## Apply

At the start of work, read the lessons the locator lists whose `applies-when` matches the task, and follow them. When a lesson changes what you do, say so in your report.

## Review the Agent Vault

Only when the user asks to review or tidy the Agent Vault's knowledge: run `bash <skill>/scripts/review.sh <vault> <project-folder-name>` (read-only), then go through its candidates with the user. A candidate is not a verdict: an old or unreferenced lesson can still be right. Change only what the user agrees to, with the usual tools (Correct above, `proposal.sh`, `record.sh`).
