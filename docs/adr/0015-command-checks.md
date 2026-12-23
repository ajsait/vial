# Command checks refuse one form that went wrong, and note a leftover stash

Status: accepted on 2026-12-22 by the maintainer ("go", to the version described in the conversation; "avoid unnecessary regressions"); the refusal of a stash was taken out on 2026-12-23 ("follow your reco"), and the note on failed tests the same day.

Agents often run tests and push in one command, or stash edits to test other code. Usually that is harmless, and wording did not change either habit. Twice it was not: a test piped into `tail` failed and the push after `&&` went ahead, and a merge conflict stopped the command that would have brought stashed edits back.

## Decision

- `hooks/command-check.sh` looks at each shell command, from Claude Code's hooks and from `pi/command-check.ts`. It refuses one form: a test piped into a filter and then, through an unbroken `&&` chain, a push or merge.
- After a command, it adds a note when a stash entry the command made is still there. It does not judge what a command printed.
- When in doubt, the command runs: a command it cannot read, an error, a missing or broken script or a timeout should change nothing (Claude Code's hook entries end in `|| true`; Pi's extension ignores any answer from a script that failed). The word `off` in `~/.config/vial/command-checks` turns all of it off.
- It gives no authority and replaces no other check. Refusals and notes state facts and safe forms, not orders: an agent does not take orders from command output.

## Considered Options

- **Refuse every command that tests and then writes, and every stash** (the first version of the spec): rejected. It would have stopped about four times as many commands, nearly all of them harmless.
- **Refuse a stash whose `pop` can be skipped**: built, then taken out in review. It stopped `git stash && git pull --rebase && git stash pop`, where leaving the edits in the stash after a conflict is right.
- **A note after a failed test and a push, and an exception for tests that are meant to fail**: built, then taken out. Whether a failure is deliberate is a guess, and two fixes to that guess still let real failures through.
  On the saved sessions the refusal needed the guess for only 6 commands, while without it 38 more notes came beside the 2 useful ones, nearly all wrong; the agent sees the failure in the output anyway.
- **Notes only**: rejected for the hidden test failure. After a push, a note comes too late.
- **More wording in the skills**: rejected. It had been tried and did not help.

## Consequences

- About 3% of the saved test sessions would have had a command refused; the agent then repeats it in a safe form.
- The script reads shell text without running it, so it can miss a form or stop a harmless command. A missed form behaves as before. Unusual forms are not added one by one.
