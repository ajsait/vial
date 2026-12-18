# Setting up Vial

This guide takes you from nothing to a first task, and covers updates, rollback, per-project use and removal. Vial installs as each agent's own plugin or package (ADR-0007); a one-time setup skill does the rest and shows every change before making it.

> Tested on a separate test machine with local copies of the packages: installing, setup, moving the Agent Vault, removal, and upgrading, rolling back and uninstalling between tags on Pi and Claude Code. Not yet verified: installing from GitHub, updating Claude Code to a new release or rolling it back from GitHub, hosted backup and the iCloud check in section 11.

## 1. Before you start

- **macOS** is tested. Linux and WSL should work but are not tested yet.
- **Git** and **bash 3.2 or later** (macOS has both).
- **At least one coding agent**, installed and logged in with your own account: [Pi](https://github.com/earendil-works/pi) or [Claude Code](https://github.com/anthropics/claude-code). [Codex](https://github.com/openai/codex) works as a preview: v1.0 was tested on Pi and Claude Code, and Codex support is planned for v1.1. Vial never installs them or logs in for you.
- **For delivery through GitHub** (pushing, pull requests, merging): `gh` (logged in with `gh auth login`), `jq`, and a secret scanner. Vial's instructions tell agents not to commit or push without one, but nothing enforces this mechanically: Pi once committed without a scan when no scanner was installed ([limitation 6](acceptance-status.md#known-limitations)). Install one before use; any of gitleaks, trufflehog, detect-secrets, ggshield or git-secrets will do (for example `brew install gh jq gitleaks`). Vial installs none of them.

## 2. Install in each agent you use

**Claude Code**

```sh
claude plugin marketplace add ajsait/vial
claude plugin install vial@vial
```

On Claude Code 2.1.275 or later, one step also works inside a session: `/plugin install vial --marketplace ajsait/vial`.

**Codex** (preview; support is planned for v1.1)

```sh
codex plugin marketplace add ajsait/vial --ref v1.0.0
codex plugin add vial@vial
```

**Pi**

```sh
pi install git:github.com/ajsait/vial@v1.0.0
```

Installing in one agent does not affect the others; install in each one you use.

## 3. Set up, once per computer

Start any of your agents and run the setup skill:

| Claude Code | Codex | Pi |
|---|---|---|
| `/vial:vial-setup` | `$vial-setup` | `/skill:vial-setup` |

It asks a few questions, one at a time, with a recommended answer you can accept in a word. When something is already set up, the recommendation is to keep it:

| Question | Recommended | What it means |
|---|---|---|
| Which agents to set up | the agents installed | Codex gets its block; Claude Code and Codex get permission to write the Agent Vault; Pi needs nothing more |
| Where the Agent Vault lives | `~/Documents/AgentVault` | The Markdown folder where Vial keeps task records, lessons, specs and your preferences. An existing folder is adopted, never overwritten. If the folder is synced by iCloud, it warns you: Git repositories there can be damaged by sync |
| Make it a Git repository | yes | A history of every note, and easy backup |
| Agents commit Agent Vault changes automatically | no | If yes, agents commit their Agent Vault changes (never your projects') |
| Agents push those commits automatically | no | Only offered when the Agent Vault has its own remote and a secret scanner is installed. Pushes happen only after the scan passes, are never forced, and a failed push never blocks your work |

Then it shows the exact steps and waits for your yes. The end state:

- `~/.config/vial/agent-vault`: one line, the Agent Vault's location (every agent reads it).
- The Agent Vault itself, with `CONTEXT.md` and `user/preferences.md`. With Git, the first commit holds only those two files.
- **Claude Code**: permission to edit files in the Agent Vault (in `~/.claude/settings.json`).
- **Codex**: a short, clearly marked block in `~/.codex/AGENTS.md` telling Codex to load Vial's instructions (Codex plugins cannot load them by themselves), and the Agent Vault in Codex's sandbox write list (`~/.codex/config.toml`).

Setup's script only reads: it works out the steps and checks the result. The agent makes each change with its own file tools after your yes, keeping a copy of each file first (in `~/.config/vial/backups/`), keeping everything else in each file, and checking the settings files are still valid. Afterwards the script's status report confirms each item. Run the setup skill again at any time: it reports what is set up, and lists nothing to do when everything is already right.

Start a new session afterwards so the agent picks up Vial.

## 4. Use it

Vial is on in every project once installed. In a project you have not onboarded, it says so once and offers to onboard; otherwise it works as usual.

```sh
cd ~/code/my-project
claude        # or codex, or pi
```

**Onboard the project once.** Ask: "Onboard this project." The agent reads the project's own instructions and test commands and creates the project's folder in the Agent Vault. It never changes your project's files.

**Work as usual.** Ask for a bug fix, a feature, a review. Vial keeps a task record as it goes, so you can stop at any time and a new session continues: just say "continue the work". Before claiming something works it runs the checks on the exact code and tells you what it did not check.

**Delivering.** Ask it to open a pull request, or to merge once checks pass. Vial merges only with your explicit say-so, through a guard that confirms the exact commit and the checks. For risky changes (money, security, permissions, data migrations, deletions, broad refactors) it first gets an independent review from a fresh session that did not write the code; the first time, it asks which reviewer to use and suggests one from the tools you have. It pushes straight to your default branch only if you ask for that yourself and all of these hold: the branch is unprotected and no rules apply to it, nothing requires a pull request, checks or a review, nothing deploys on that push (or you said it may), the change does not need a review (or you waived it), and the tests and the secret scan pass on the exact commit.

**Claude Code permission prompts.** Vial's session hook already shows the agent the project's state, so the first command needs no approval. Other commands follow Claude Code's usual permission prompts.

## 5. Projects

- **Several tasks in one repository** are fine: each has its own record, and the agent resumes the one you name or asks which. Run parallel agents in separate Git worktrees.
- **A moved or re-cloned repository**: Vial recognises the project by its first commit and, with your yes, reconnects it so its tasks and knowledge carry over.
- **A project registered before its first commit**, or from a shallow clone, is matched only for the checkout you onboarded or confirmed; any other checkout at that path is asked first.
- **Stop using Vial for a project**: ask the agent to offboard it. Its knowledge stays in the Agent Vault; onboarding the project again reactivates it.
- Vial never deletes project knowledge. To remove it, delete the project's folder in the Agent Vault yourself.

## 6. Backing up the Agent Vault

If the Agent Vault is a Git repository, commit when you like, scanning the staged notes for secrets first (gitleaks here, or your own scanner); if the scan finds something, take it out of the notes before committing (the examples use the default location; use yours if you chose another):

```sh
cd ~/Documents/AgentVault && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] && git add -A && gitleaks git --staged --redact --no-banner && git commit -m "notes"
```

To back it up off your machine, create a **private** repository (it holds notes about your projects, including their folder paths). The commands below stop at the first step that fails: they check that the folder is the Agent Vault's own repository (not a project inside it or around it) and that the GitHub repository is private, add it as a separate `backup` remote (so an existing remote is never reused) and check that it pushes only there (Git settings can rewrite a remote's address), scan, then push:

```sh
cd ~/Documents/AgentVault && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] \
  && [ "$(gh repo view github.com/<you>/agent-vault --json visibility -q .visibility)" = PRIVATE ] \
  && git remote add backup git@github.com:<you>/agent-vault.git \
  && [ "$(git remote get-url --push --all backup)" = git@github.com:<you>/agent-vault.git ] \
  && gitleaks git . && git push -u backup HEAD    # or your own scanner: push only if it finds nothing
```

For later backups, run the same checks, also check that the `backup` remote still pushes only to that repository, then push to it by name rather than with plain `git push`, whose destination your Git settings can change:

```sh
cd ~/Documents/AgentVault && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] \
  && [ "$(gh repo view github.com/<you>/agent-vault --json visibility -q .visibility)" = PRIVATE ] \
  && [ "$(git remote get-url --push --all backup)" = git@github.com:<you>/agent-vault.git ] \
  && gitleaks git . && git push backup HEAD
```

To restore, clone that private repository into a **new, empty folder**. Check that the notes and latest commit are the ones you expect. Run the setup skill, choose the restored folder as the Agent Vault and keep its Git history and preferences. If the old location is still recorded, review the permission changes before agreeing. Check the location in the final status. Start a fresh session in your project and ask where the work stands before making changes. Keep the old folder until you have verified the restore.

## 7. Updates and rollback

Pi and Codex install a specific version (a tag such as `v1.0.0`), so updating is always your choice; Claude Code installs the latest release from Vial's marketplace and updates only when you ask:

| Agent | Update to a newer version | Roll back |
|---|---|---|
| Claude Code | `claude plugin marketplace update vial` then `claude plugin update vial@vial` (third-party marketplaces do not update by themselves) | not yet verified: how Claude Code pins a marketplace to a tag is checked when the repository is public. Until then there is no verified way back to an earlier release: reinstalling gives the latest release again. To stop using a bad release, uninstall it (section 9) |
| Codex | `codex plugin marketplace remove vial`, then add it again with the new `--ref`, then `codex plugin add vial@vial` | the same, with the earlier `--ref` |
| Pi | `pi remove git:github.com/ajsait/vial` then `pi install git:github.com/ajsait/vial@<new tag>` | the same, with the earlier tag |

Your Agent Vault and settings are untouched by updates. Codex's block in `AGENTS.md` does not depend on the version, so it needs no change.

## 8. Only in some projects

To have Vial on only in chosen projects, install it per project instead of for your user:

- **Claude Code**: inside the project, `claude plugin install vial@vial --scope project`.
- **Pi**: inside the project, `pi install --local git:github.com/ajsait/vial@v1.0.0`.
- **Codex** has no per-project install; Vial is on in every Codex project once its block is in `~/.codex/AGENTS.md`.

A per-project install writes the project's own agent settings (`.claude/settings.json`, `.pi/settings.json`); if you commit them, everyone working on the project gets Vial too. To remove it, run inside the project `claude plugin uninstall vial@vial --scope project` or `pi remove --local git:github.com/ajsait/vial`. Per-project installs are not tested yet.

## 9. Remove

1. Run the setup skill and ask it to remove the setup (or one agent's setup). It lists the steps and does them on your yes: it takes out the Codex block and the recorded location, keeping a copy of each file, and asks about each permission entry for the Agent Vault (Codex's sandbox entry, Claude Code's permission), removing only those you added for Vial. It never touches the Agent Vault. If removal is interrupted, ask again: it lists what is still there.
2. Uninstall in each agent:

| Claude Code | Codex | Pi |
|---|---|---|
| `claude plugin uninstall vial@vial` and `claude plugin marketplace remove vial` | `codex plugin remove vial@vial` and `codex plugin marketplace remove vial` | `pi remove git:github.com/ajsait/vial` |

For a per-project install, use the commands in section 8.

Your Agent Vault, projects, other skills, logins and agents are never touched.

## 10. Where settings live, and which wins

For ordinary preferences, start with **Vial defaults**, then apply **your saved preferences**, **trusted project conventions**, and finally **your explicit choices for this task**. Later choices win when they conflict; unrelated preferences still apply. For example, a project can choose a different changelog bullet from your usual one, and you can choose a heading just for today's entry.

This order never grants permission. Platform controls, mandatory checks, consent and security rules still apply at every layer. A repository cannot authorise a push, opt you into automatic Agent Vault commits or waive a required review. Project requirements can be stricter, even when your task asks for less.

| Setting | Where | Order |
|---|---|---|
| Agent Vault location | `${XDG_CONFIG_HOME:-~/.config}/vial/agent-vault` (written during setup; Vial's only file of its own) | `VIAL_AGENT_VAULT` (for testing), then that file, then `~/Documents/AgentVault` if it exists |
| Agent Vault Git choices, your reviewer, other standing preferences | `user/preferences.md` in the Agent Vault | your words in the conversation override them; a file never grants permission beyond them (ADR-0003) |
| A project's delivery requirements | `policy.md` in the project's Agent Vault folder, and the repository's own rules | they only add requirements, never remove one |

To inspect the effective setup, ask the setup skill for status. It shows the Agent Vault in use, its Git choices and what is set up in each agent. It does not resolve project and task preferences. In the project, ask: “Before changing anything, compare my Agent Vault preferences, this project's instructions and policy, and my choices for this task. Tell me which settings apply, where each came from and which permissions are still needed.” Check the cited files and the current conversation.

## 11. Help

- The setup skill's status report: run the skill and ask for the status, or run `bash <Vial home>/skills/vial-setup/scripts/setup.sh status`.
- **Codex ignores Vial**: check that `~/.codex/AGENTS.md` has Vial's block and that no `~/.codex/AGENTS.override.md` exists (Codex reads that file instead).
- **The agent cannot write to the Agent Vault**: run the setup skill again; it checks Claude Code's permission and Codex's sandbox entry.
- **iCloud**: setup notes it when the Agent Vault is inside iCloud Drive, or inside Desktop or Documents while "Desktop & Documents" syncing is on. The second check is not verified on a Mac with that syncing on; if yours syncs Documents, choose a folder outside it.
- `docs/support-matrix.md`: what is tested with which versions.
