---
name: vial-learn
description: Turn a verified lesson from real work into durable, correctly scoped knowledge in the Agent Vault, correct knowledge that evidence contradicts, and stage proposed changes to Vial's own procedures for approval. Use when the user corrects you or states a lasting convention or preference, when you verify something non-obvious that would be expensive to rediscover, when you fix a defect that escaped earlier checks, or when a stored lesson turns out wrong.
---

# Learn

`<skill>` is this directory; `<vault>` is the Agent Vault. Learning is part of finishing work, not a ritual: most tasks teach nothing worth keeping.

## Is it a lesson?

Keep it only if it is reusable, verified, and not cheaply recoverable from the code or Git. Signals:

- a user correction or a stated convention, rule or preference;
- a non-obvious technique or root cause you verified;
- a recurring mistake or a check that keeps failing;
- a defect that escaped earlier checks, when the gap could recur: once the fix is verified, record why the original evidence missed it (the gap in the tests or review), linked to the change that introduced it;
- a stored lesson or instruction that proved wrong or stale.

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

Proposals use `<skill>/templates/proposal.md`. Tell the user what you saved or proposed, and where.

## Correct

When current evidence contradicts a lesson or preference, do not follow it silently and do not delete it. Either fix it in place and add a dated `Corrected` line with the evidence, or set `status: superseded`, add `superseded-by`, and write the replacement. Only the user can change their own preferences: ask before editing them.

## Apply

At the start of work, read the lessons the locator lists whose `applies-when` matches the task, and follow them. When a lesson changes what you do, say so in your report.
