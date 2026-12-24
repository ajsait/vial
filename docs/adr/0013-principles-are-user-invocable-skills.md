# The vendored principles are skills the user can invoke, as Pstack ships them

Status: accepted on 2026-12-19 by the maintainer ("for now i want to follow how pstack does it", then "proceed" on the plan). Supersedes ADR-0006's last sentence ("The vendored principles are not skills to the harnesses").

Pstack ships its principles as skills, each with `disable-model-invocation: true`: the model never picks one from a description; its `/poteto-mode` index tells the agent which to read and when, and the user can still run any of them by hand. Vial kept the index (`core/ENTRY.md`) but did not register the principles, so the user could not run one.

## Decision

- The Pi package (`package.json`) and the Claude Code plugin (`.claude-plugin/plugin.json`) list `principles/pstack` as a skills folder beside `skills`. The files stay verbatim copies (`principles/pstack/PROVENANCE.md`); they keep their upstream names.
- `core/ENTRY.md` stays the index agents use; nothing else changes for them.
- Every vendored principle must keep `disable-model-invocation: true` (a repository test checks it), so registering them adds no description to any session's prompt.
- Codex (a preview) is unchanged; its skills setting does not honour that field in a way verified here.

## Consequences

- Pi offers `/skill:principle-<name>`; Claude Code offers `/vial:principle-<name>`.
- A user who also installs Pstack in Pi sees a name-collision warning; Pi keeps the first it finds, which may be a different Pstack revision from Vial's pinned copies. Claude Code prefixes each plugin's skills, so they do not collide there.

## Verified (19 Dec 2026, on the maintainer's machine)

- `claude plugin validate .`: passes; skills 7 -> 31. `claude --plugin-dir . plugin details vial` lists the 24 principles.
- Claude Code 2.1.353 (`-p`, Haiku): `/vial:principle-prove-it-works` loads the skill with this change and not without it; the model's own list of available skills is the same with and without it (no principle named), and the session's prompt tokens differ by 35 of about 34,900.
- Pi 1.10.0 (`-p`, project package, `--approve`): `/skill:principle-prove-it-works` loads the skill with this change and not without it; the model's list of available skills is the same with and without it.

## Update, 2026-12-21

`core/ENTRY.md` no longer lists the principles by name; it points at `principles/pstack/` and says to list the folder and read one when its situation arises (maintainer-approved measurement, M7 close item F5). Across about 3,000 evaluation sessions agents never opened a principle file, and a paired Pi comparison (base vs pointer, three runs each of remove-dead-feature, review-branch-heldout, refactor-heldout and deliver-one-pr) gave identical scores and no principle reads in either arm. The pointer saves about 720 bytes (about 180 tokens) on every call. Registration as user-invocable skills is unchanged.

## Update, 2026-12-23

`core/ENTRY.md` now names only the one principle with a trigger (two failed fixes that share a premise: attack-the-premise) by its full path, and says that the others are beside it. It no longer asks agents to list the folder: they never did.
