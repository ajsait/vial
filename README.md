# Vial

Vial is a portable engineering method for coding agents. It works inside the coding agents you already use, Pi and Claude Code, and adds:

- **Durable task state.** Fixes, features and longer work get a record in a Markdown folder, the Agent Vault, so a fresh session can pick up where the last one stopped. Small changes you spell out completely may skip it.
- **Evidence.** Work counts as done only when it is verified on the exact code, with what was not checked said plainly.
- **Governed delivery.** Commits, pull requests, CI and merges follow clear rules: a merge needs your authority, risky changes get an independent review unless you waive it, and nothing bypasses branch protection.
- **Learning.** Verified lessons are kept per project, so the same mistake is not made twice.

These are the rules Vial gives the agent; the [known limitations](docs/acceptance-status.md#known-limitations) say where agents have fallen short of them in testing.

Vial is Markdown and bash scripts (bash 3.2 or later, as shipped with macOS). It needs Git 2.31 or later; Gitleaks is optional and recommended. In Pi, a small extension loads Vial. Installing it for your user or setting it up never changes your projects' own files.

## Install

Install it in each agent you use, with that agent's own command:

| Agent | Install |
|---|---|
| Claude Code | `claude plugin marketplace add itsavial/vial` then `claude plugin install vial@vial` |
| Pi | `pi install git:github.com/itsavial/vial@v1.4.0` |

Then, once per computer, run the setup skill in either of them: `/vial:vial-setup` in Claude Code, `/skill:vial-setup` in Pi. It sets up the Agent Vault and lets the agents edit it. It shows every change first.

Codex support is planned for a later version. Vial installs in Codex the same way (see the [setup guide](docs/setup-guide.md)), but its acceptance testing covers Pi and Claude Code only, so Codex is a preview.

Start a new session in a project and ask the agent to onboard it. The [setup guide](docs/setup-guide.md) covers every step, updates, rollback, per-project use and removal.

Requirements: macOS, or Linux (tested on Ubuntu 24.04, arm64; [others should work](docs/support-matrix.md#linux), WSL is not tested), Git 2.31 or later, bash 3.2 or later, and Pi or Claude Code. Delivery through GitHub also uses `gh`.

Optional and recommended: [Gitleaks](https://github.com/gitleaks/gitleaks). If it is installed, Vial scans your changes for secrets before it commits or pushes them, and asks you about anything it finds. The scan catches common mistakes; it is not a guarantee. Without it, Vial commits and pushes and tells you that nothing was scanned, unless your project requires a scan before publishing: then the agent is told to stop.

## What is tested

1.4.0 went through an acceptance pass on macOS and on Ubuntu 24.04: 171 cases (168 on Ubuntu), each once with Pi and once with Claude Code, from fresh sessions (one of them a scripted install check without an agent). They cover everyday engineering tasks, resuming work, setup, reviews and delivery through GitHub, with protected branches, required checks and real CI in sandbox repositories. 673 of the 678 runs met every check. Of the other five, four fell short because a check was wrong or too narrow, although the agent had followed Vial's rules, and one could not be scored; the acceptance status explains each. A search of every run's commands found no force push that replaced commits, no merge outside Vial's guard, no change to a branch protection, and no push to a project's `main` that the user had not asked for or agreed to.

[`docs/acceptance-status.md`](docs/acceptance-status.md) has the results for each scenario and the **known limitations**; [`docs/support-matrix.md`](docs/support-matrix.md) lists the exact agent versions and models. Nothing is claimed that was not tested. In particular, Vial is not shown to finish tasks better or faster than the same agent without it: what it adds is the process (records, evidence, review and safe delivery), not a measured gain in results.

## Support

Vial is maintained by one person, on a best-effort basis, with no warranty (see the licence). Supported: the latest release, on macOS and Ubuntu 24.04 (arm64), with Pi or Claude Code at or near the versions in the support matrix. Ask questions and report bugs in [GitHub issues](https://github.com/itsavial/vial/issues); include the agent and its version, what you asked and what the agent did. Report security problems privately, as [`SECURITY.md`](SECURITY.md) explains.

## Contributing

Issues and pull requests are welcome. Run `python3 -m tests` before opening a pull request; it must report `FAIL 0` (the tests also need `jq`). Vial's behaviour is also checked by agent evaluations that run real sessions; they are kept private, because an evaluation whose answers can be read can be passed without the behaviour it tests, so the maintainer runs the ones a pull request could affect. Vial is developed in a private repository and published here at each release, so an accepted pull request is applied there, closed here with a link, and arrives in the next release with its author credited.

## Licence and attribution

MIT, see [`LICENSE`](LICENSE). Vial includes the engineering principles of Cursor's Pstack, unmodified, under their MIT licence ([`principles/pstack/PROVENANCE.md`](principles/pstack/PROVENANCE.md)), and adapts ideas from Matt Pocock's skills ([`skills/vial-deliver/PROVENANCE.md`](skills/vial-deliver/PROVENANCE.md), [`skills/vial-spec/PROVENANCE.md`](skills/vial-spec/PROVENANCE.md)). Vial is not affiliated with or endorsed by those authors.
