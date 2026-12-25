# Support matrix

Vial is tested, not assumed, per agent and platform. A combination not listed is not tested, and no support is claimed for it. Results per case are in the [acceptance status](acceptance-status.md).

## 1.3.0: supported

| Agent | Version tested | Model in testing | How Vial loads |
|---|---|---|---|
| Pi | 1.11.0 | `claude-opus-5-6`, thinking medium | Pi package (`pi install`); one extension gives each session Vial's instructions, another runs the [command checks](setup-guide.md#4-use-it) |
| Claude Code | 2.1.358 | `claude-opus-5-6`, effort medium | Claude Code plugin from Vial's marketplace; a `SessionStart` hook gives Vial's instructions at startup, resume and compaction; hooks on the Bash tool run the [command checks](setup-guide.md#4-use-it) |

Platform: macOS 27.2 on Apple silicon (arm64), Git 2.54.0, bash 3.2 or later, for delivery through GitHub `gh` 2.106.1, and optionally gitleaks 8.30.1. Nearby versions of the other tools should work; differences in an agent's behaviour between versions are not tested.

**Opus 5.5** (`claude-opus-5-5`, medium) was the model in the acceptance passes up to 1.2.0. It was not tested with 1.3.0.

**Codex** (0.177.1, `gpt-6.2-sol`) ran in Vial's earlier development evaluations, with some failures recorded then, and installs as a Codex plugin, but it is not part of the acceptance testing. It stays a preview until a later version.

## Installation

Tested in the evaluation machine with local copies of the packages: install, the `vial-setup` skill carried out end to end by the agent (first setup, an identical rerun, one setting changed, moving the Agent Vault, removal, a retry after a failure, adding a second agent later), upgrade, rollback and uninstall between version tags, and a full resume walk after restoring the Agent Vault from a Git backup. From GitHub, in throwaway homes on the evaluation machine: installing v1.0.0 (19 Dec 2026, Pi 1.9.1 and Claude Code 2.1.341), and, right after its publication, a new install of v1.1.0, the update from 1.0.0 and uninstalling (23 Dec 2026, Pi 1.11.0 and Claude Code 2.1.356). Each install and update gave exactly the tag's files (Pi also leaves a generated `package-lock.json`), and a session on each updated install loaded the new version. For Claude Code, 1.0.0 was put in place for that test by resetting the marketplace copy to its tag, and the session started from the installed folder, because the throwaway home had no login. 1.2.0 was checked the same way right after its publication (25 Dec 2026, same agent versions): a new install, the update from 1.1.0 and uninstalling. Rolling back from GitHub is not verified.

Commands: the [setup guide](setup-guide.md).

| | Pi | Claude Code |
|---|---|---|
| Vial's instructions | the package's extension, added to the system prompt for each run | the plugin's `SessionStart` hook, which also runs the project locator |

## Differences between the agents that matter

- **Claude Code reads `AGENTS.md` by itself only from version 2.1.277, and only without a `CLAUDE.md`** (or `.claude/CLAUDE.md` or `CLAUDE.local.md`) in the project or above it. Otherwise that file has to import it with `@AGENTS.md`. Checked with 2.1.356. See [shared project instructions](setup-guide.md#4-use-it).
- **Claude Code's permissions:** setup adds permission to edit the Agent Vault (`~/.claude/settings.json`). Other commands follow Claude Code's usual permission prompts.
- **Independent review:** `vial-deliver` starts the reviewer as a fresh session of an agent you choose, with its input closed (Claude Code's shell otherwise leaves it open, and `pi -p` waits for it).
- **Codex (preview)** loads Vial through a short block that setup adds to `~/.codex/AGENTS.md`, because Codex plugins cannot load instructions themselves. Its default sandbox keeps `.git` read-only, so committing and pushing need your approval.

## How the testing ran

Evaluation sessions run unattended in a separate macOS virtual machine (Tart), never on a personal account: the agent's shell is pre-approved there, which is only safe in a disposable environment. Delivery cases use disposable public GitHub repositories with synthetic content and GitHub-hosted CI; most have a protected `main` with a required check, and a few leave it unprotected to test permitted direct pushes. The independent reviewer in those cases was Pi with `gpt-6.2-sol`, thinking medium. Scoring runs outside that machine.

## Not tested

Linux, WSL, Windows; other models or effort levels; OpenCode and other agents; rolling back to an earlier release from GitHub; per-project installs; Agent Vault backup to GitHub over HTTPS. `gh event listen` is not used: `vial-deliver` watches checks with `gh pr checks --watch`.
