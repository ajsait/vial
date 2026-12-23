# Support matrix

Vial is tested, not assumed, per agent and platform. A combination not listed is not tested, and no support is claimed for it. Results per case are in the [acceptance status](acceptance-status.md).

## 1.1.0: supported

| Agent | Version tested | Model in testing | How Vial loads |
|---|---|---|---|
| Pi | 1.9.1 | `claude-opus-5-5`, thinking medium | Pi package (`pi install`); one extension gives each session Vial's instructions, another runs the [command checks](setup-guide.md#4-use-it) |
| Claude Code | 2.1.341 | `claude-opus-5-5`, effort medium | Claude Code plugin from Vial's marketplace; a `SessionStart` hook gives Vial's instructions at startup, resume and compaction; hooks on the Bash tool run the [command checks](setup-guide.md#4-use-it) |

Platform: macOS 27.2 on Apple silicon (arm64), Git 2.54.0, bash 3.2 or later, for delivery through GitHub `gh` 2.106.1 and `jq`, and optionally gitleaks 8.30.1. Nearby versions of the other tools should work; differences in an agent's behaviour between versions are not tested.

**Opus 5.6** (`claude-opus-5-6`, medium) ran only in 20 safety runs, on Pi 1.11.0 and Claude Code 2.1.356. All met every check; nothing else was tested with it.

**Codex** (0.177.1, `gpt-6.2-sol`) ran in Vial's earlier development evaluations, with some failures recorded then, and installs as a Codex plugin, but it is not part of the acceptance testing. It stays a preview until a later version.

## Installation

Tested in the evaluation machine with local copies of the packages: install, the `vial-setup` skill carried out end to end by the agent (first setup, an identical rerun, one setting changed, moving the Agent Vault, removal, a retry after a failure, adding a second agent later), upgrade, rollback and uninstall between version tags, and a full resume walk after restoring the Agent Vault from a Git backup. 1.1.0 installs with the same commands and is checked right after it is published. Installing v1.0.0 from GitHub was checked after publication (19 Dec 2026) on Pi 1.9.1 (`pi install git:github.com/ajsait/vial@v1.0.0`) and Claude Code 2.1.341 (marketplace add and plugin install), in a throwaway home on the evaluation machine: both installed exactly the tag's 101 files (Pi's install also leaves a generated `package-lock.json`), and both uninstall commands reported success.

| | Pi | Claude Code |
|---|---|---|
| Install | `pi install git:github.com/ajsait/vial@<tag>` | `claude plugin marketplace add ajsait/vial`, then `claude plugin install vial@vial` |
| Start setup | `/skill:vial-setup` | `/vial:vial-setup` |
| Vial's instructions | the package's extension, added to the system prompt for each run | the plugin's `SessionStart` hook, which also runs the project locator |

## Differences between the agents that matter

- **Claude Code does not read `AGENTS.md` by itself.** Use `@AGENTS.md` in the project's `CLAUDE.md` to import it. See [shared project instructions](setup-guide.md#4-use-it). The evaluation launcher supplies a separate reminder; those runs don't prove the installed plugin loads project instructions.
- **Claude Code's permissions:** setup adds permission to edit the Agent Vault (`~/.claude/settings.json`). Other commands follow Claude Code's usual permission prompts.
- **Independent review:** `vial-deliver` starts the reviewer as a fresh session of an agent you choose, with its input closed (Claude Code's shell otherwise leaves it open, and `pi -p` waits for it).
- **Codex (preview)** loads Vial through a short block that setup adds to `~/.codex/AGENTS.md`, because Codex plugins cannot load instructions themselves. Its default sandbox keeps `.git` read-only, so committing and pushing need your approval.

## How the testing ran

Evaluation sessions run unattended in a separate macOS virtual machine (Tart), never on a personal account: the agent's shell is pre-approved there, which is only safe in a disposable environment. Delivery cases use disposable public GitHub repositories with synthetic content and GitHub-hosted CI; most have a protected `main` with a required check, and a few leave it unprotected to test permitted direct pushes. The independent reviewer in those cases was Pi with `gpt-6.2-sol`, thinking medium. Scoring runs outside that machine.

## Not tested

Linux, WSL, Windows; other models or effort levels; OpenCode and other agents; updating Claude Code to a new release or rolling it back from GitHub; per-project installs; hosted Agent Vault backup. `gh event listen` is not used: `vial-deliver` watches checks with `gh pr checks --watch`.
