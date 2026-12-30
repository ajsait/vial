# Security

## Reporting a vulnerability

Please report security problems privately, not in a public issue: use **Report a vulnerability** on the repository's [Security tab](https://github.com/itsavial/vial/security/advisories/new) (GitHub's private vulnerability reporting). Include what you did, what happened, the agent and its version, and the smallest example that shows it.

In scope: anything in this repository that could harm a Vial user, for example:

- an instruction or script that leads the agent to push, merge or publish without the user's authority, or past a branch protection, a required check or a finding of the secret scan;
- a script that runs untrusted input, writes outside the folders it should, or leaks secrets or private notes;
- text in a project or the Agent Vault that can grant the agent a permission the user did not give.

The agents themselves (Pi, Claude Code), their models and GitHub are out of scope; report those to their makers.

## What to expect

Vial is maintained by one person on a best-effort basis. Reports are acknowledged and investigated; confirmed problems are fixed in a new release, with credit if you want it. Only the latest release is supported.
