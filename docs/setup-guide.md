# Setting up Vial

This guide takes you from nothing to a first task, and covers updates, rollback, per-project use and removal. Vial installs as each agent's own plugin or package (ADR-0007); a one-time setup skill does the rest and shows every change before making it.

> Tested on a separate test machine with local copies of the packages: installing, setup, moving the Agent Vault, removal, and upgrading, rolling back and uninstalling between tags on Pi and Claude Code. From GitHub, right after 1.4.0 was published: a new install, the update from 1.3.0 and uninstalling, on Pi and Claude Code, on macOS and Ubuntu 24.04. Not yet verified: rolling back to an earlier release from GitHub, a backup to GitHub over HTTPS (over SSH it was tried once by hand) and the iCloud check in section 11.

## 1. Before you start

- **macOS**, or **Linux**: Ubuntu 24.04 on arm64 is tested with nearly all the cases that ran on macOS. Other distributions and x86-64 should work but are not tested ([details](support-matrix.md#linux)). WSL is not tested either.
- **Git 2.31 or later** and **bash 3.2 or later** (macOS has both). With an older Git, Vial says so and finds no project.
- **At least one coding agent**, installed and logged in with your own account: [Pi](https://github.com/earendil-works/pi) or [Claude Code](https://github.com/anthropics/claude-code). [Codex](https://github.com/openai/codex) works as a preview: acceptance testing covers Pi and Claude Code, and Codex support is planned for a later version. Vial never installs them or logs in for you.
- **For pull requests and merging on GitHub:** `gh` (logged in with `gh auth login`).
- **Optional and recommended: [Gitleaks](https://github.com/gitleaks/gitleaks)** (tested with 8.30.1). Vial installs none of these.

If Gitleaks is installed, Vial scans once before each commit (the staged changes) and each push (the outgoing commits). Two things go without a scan: the two files with which setup starts a new Agent Vault, and a tag, which goes on a commit that is already on the host. The scan works as Gitleaks normally does: on changed lines, with your project's own settings, ignore file and allow comments. If it finds something, nothing is written and the agent asks you whether it is fake; only after your yes does it add an allow note. The note covers that rule on that line, not the value: a different value put there later passes too, so the agent is told to ask again when a staged change alters the value on an allowed line, whoever made it. The scan catches common mistakes and is not a guarantee: it does not look inside binary files, archives or Git LFS content. If Gitleaks is not installed or cannot run, the commit or push goes ahead, and the agent tells you that it was not scanned. If your project requires a scan before publishing, the agent tells the script so, and nothing is pushed when the scan cannot run or breaks halfway. Your project's own Git hooks run as usual.

## 2. Install in each agent you use

**Claude Code**

```sh
claude plugin marketplace add itsavial/vial
claude plugin install vial@vial
```

**Codex** (preview; support is planned for a later version)

```sh
codex plugin marketplace add itsavial/vial --ref v1.4.0
codex plugin add vial@vial
```

**Pi**

```sh
pi install git:github.com/itsavial/vial@v1.4.0
```

Installing in one agent does not affect the others; install in each one you use.

## 3. Set up, once per computer

Start any of your agents and run the setup skill:

| Claude Code | Codex | Pi |
|---|---|---|
| `/vial:vial-setup` | `$vial-setup` | `/skill:vial-setup` |

It asks a few questions, one at a time, with a recommended answer you can accept in a word. When something is already set up, the recommendation is to keep it, except for automatic commits and pushes when you have or want a private backup:

| Question | Recommended | What it means |
|---|---|---|
| Which agents to set up | the agents installed | Codex gets its block; Claude Code and Codex get permission to write the Agent Vault; Pi needs nothing more |
| Where the Agent Vault lives | `~/Documents/AgentVault` | The Markdown folder where Vial keeps task records, lessons, specs and your preferences. An existing folder is adopted, never overwritten. If the folder is synced by iCloud, it warns you: Git repositories there can be damaged by sync |
| Make it a Git repository | yes | A history of the notes that are committed, and easy backup |
| Back it up to a private GitHub repository | yes | Without it the notes are only on this computer. Needs `gh`, signed in; asked when the Agent Vault has no remote ([section 6](#6-backing-up-the-agent-vault)) |
| Agents commit Agent Vault changes automatically | yes with a private backup, otherwise no | If yes, agents commit their Agent Vault changes (never your projects'). Notes that nobody commits are in no backup |
| Agents push those commits automatically | yes | Without it the backup stays as it is until you push. Only offered when the Agent Vault has its own remote called `origin` ([section 6](#6-backing-up-the-agent-vault)). Agents push only there, only if it is the only remote and GitHub says that it is private (or it is a plain folder, where you decide who can read it), never by force, and a failed push never blocks your work |

Then it shows the exact steps and waits for your yes. The end state:

- `~/.config/vial/agent-vault`: one line, the Agent Vault's location (every agent reads it).
- The Agent Vault itself, with `CONTEXT.md` and `user/preferences.md`. With Git, the first commit holds only those two files.
- **Claude Code**: permission to edit files in the Agent Vault (in `~/.claude/settings.json`, or in the folder that `CLAUDE_CONFIG_DIR` names).
- **Codex**: a short, clearly marked block in `~/.codex/AGENTS.md` telling Codex to load Vial's instructions (Codex plugins cannot load them by themselves), and the Agent Vault in Codex's sandbox write list (`~/.codex/config.toml`).

Setup's script only reads: it works out the steps and checks the result. The agent makes each change with its own file tools after your yes, keeping a copy of each file first (in `~/.config/vial/backups/`), keeping everything else in each file, and checking the settings files are still valid. Afterwards the script's status report confirms each item. Run the setup skill again at any time: it reports what is set up, and lists nothing to do when everything is already right.

Start a new session afterwards so the agent picks up Vial.

## 4. Use it

Vial is on in every project once installed. In a project you have not onboarded, it says so once and offers to onboard. It works as usual there, but does not merge or push to the default branch until you onboard it.

```sh
cd ~/code/my-project
claude        # or codex, or pi
```

**Onboard the project once.** Ask: "Onboard this project." The agent reads the project's instructions and test commands and creates a folder in the Agent Vault. Registration doesn't change your project files.

**Share project instructions.** A new project, even a minimal one, gets an `AGENTS.md` at its root with the shared guidance. Pi, Codex and Claude Code all read it, whichever of them you installed. Vial respects file limits and opt-outs, and asks first if permission is unclear.

Claude Code reads `AGENTS.md` by itself since version 2.1.277, but only while there is no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the project or a folder above it (your own `~/.claude/CLAUDE.md` does not count). If your project has one, Vial offers to add the line `@AGENTS.md` to the root `CLAUDE.md`, which imports it. That is a separate edit and needs your yes; declining it doesn't affect registration. Your existing text stays, an existing import isn't repeated, and Vial leaves linked or unclear files alone and says why. A `CLAUDE.md` that an earlier version of Vial made just for the import can stay. You can delete it if it holds nothing else and none of the other Claude files above exists.

**Work as usual.** Ask for a bug fix, a feature, a review. Vial keeps a task record as it goes, so you can stop at any time and a new session continues: just say "continue the work". The record shows when work was queued, started, blocked, paused, resumed or finished, with reasons. Time in progress is elapsed time, not hours worked. Older records keep their gaps. A linked pull request identifies the work, not its current approval or check status. Before claiming something works Vial runs the checks on the exact code and tells you what it did not check.

**Delivering.** Ask it to open a pull request, or to merge once checks pass. A small change the request spells out completely, needing no independent review, needs no task record when it stops at a pull request: the pull request holds its state. Vial merges only with your explicit say-so, through a guard that confirms the exact commit and the checks. If you ask only for the merge and something stops it (a failed check, a conflict, a review finding), the agent says so, suggests a repair and asks before it changes the pull request; ask it to fix or deliver the change if you want that done as well. For risky changes (money, security, permissions, data migrations, deletions, broad refactors) it first gets an independent review from a fresh session that did not write the code, unless you waive it for that change (a review that your project or GitHub requires cannot be waived); the first time, it asks which reviewer to use and suggests one from the tools you have. The guard reads that review's report too: it refuses the merge when the review was of another commit or a critical or high finding is still open. The agent tells you about an open high one, and you can accept it in your own words; a critical one has to be fixed, or withdrawn in a new review. The guard trusts what the agent gives it: the report, your acceptance, or the reason why no review is needed. It pushes straight to your default branch only if you ask for that yourself and all of these hold: the branch is unprotected and no rules apply to it (a private repository on GitHub's free plan cannot have any), nothing requires a pull request, checks or a review, nothing deploys on that push (or you said it may), the change does not need a review (or you waived it), the tests pass on the exact commit, and the secret scan, if it can run, finds nothing. It replaces commits you have already pushed (to reword or squash them) only on its own task branch and only after asking you each time.

**If you're the only code owner.** Suppose `main` requires code-owner approval and you're the only code owner for the files you're changing. You can open a pull request, but you can't approve your own. That approval remains mandatory, so Vial won't merge the pull request, even if you own the repository and all checks pass. Vial's independent review doesn't count as GitHub approval. A `CODEOWNERS` entry alone tells you who owns a path, not whether approval is required. The agent tells you so as soon as the pull request is open and notes it for the project, so that next time it says it before it starts. If you asked for something after the merge, such as a release tag, it waits about 30 minutes for the merge and goes on after it; if you merge later, tell it.

**Command checks.** On Pi and Claude Code, Vial stops one kind of shell command before it runs, because it can hide a problem: a test piped into a filter such as `tail` and then `&&` a push or merge, where a failed test would be pushed too. The agent sees why, and a safe form. After a command, the agent gets a note if a `git stash` entry the command made is still there. The checks read the command's text and the list of stash entries, not what the command printed, and send nothing. They recognise common ways of writing these commands, not all, and can be wrong; when they cannot read a command, it runs. To turn all of this off, put the word `off` in `~/.config/vial/command-checks` (`mkdir -p ~/.config/vial && echo off > ~/.config/vial/command-checks`); delete the file to turn it on again.

**Claude Code permission prompts.** Vial's session hook normally shows the agent the project's state without a prompt; when that is too long, the agent runs the lookup itself, which can ask. Other commands follow Claude Code's usual permission prompts. Its rules look at the command the agent types, and Vial commits, pushes and merges through scripts of its own. So a rule that allows `git push` does not stop the question for Vial's pushes, and a rule that denies `gh pr merge` may not stop Vial's merge script: to be sure, deny `merge-guard.sh` too, and `scan-write.sh` if you deny `git push`. Vial merges only when you ask it to.

## 5. Projects

- **Several tasks in one repository** are fine: each has its own record, and the agent resumes the one you name or asks which. Run parallel agents in separate Git worktrees.
- **A moved or re-cloned repository**: Vial recognises the project by its first commit and, with your yes, reconnects it so its tasks and knowledge carry over.
- **A project registered before its first commit**, or from a shallow clone, is matched only for the checkout you onboarded or confirmed; any other checkout at that path is asked first.
- **Stop using Vial for a project**: ask the agent to offboard it. Its knowledge stays in the Agent Vault; onboarding the project again reactivates it.
- Vial never deletes project knowledge. To remove it, delete the project's folder in the Agent Vault yourself.

## 6. Backing up the Agent Vault

If the Agent Vault is a Git repository, commit when you like, scanning the staged notes for secrets first (gitleaks here, or your own scanner); if the scan finds something, take it out of the notes before committing. If you staged a note and edited it again since, settle first which version counts: `git add -A` keeps only the newer one (the examples use the default location; use yours if you chose another; without gitleaks leave its part out):

```sh
cd ~/Documents/AgentVault && [ "$(git rev-parse --show-toplevel)" = "$(pwd -P)" ] && git add -A && gitleaks git --staged --redact --no-banner && git commit -m "notes"
```

**To back it up off your machine,** run the setup skill and say yes to the backup question (it needs the GitHub CLI, `gh`, signed in). Setup shows the name of the repository first. After your yes, a script creates it as **private** on GitHub, or uses an existing one that is private and empty, connects it as the Agent Vault's `origin`, scans the notes and their history if Gitleaks is installed, pushes, and checks that they arrived. If anything is not as it should be, it stops before sending your notes and takes the connection out again; if the connection breaks while it sends them, it says that the result is not known and how to finish. It never deletes a repository. You can also run it yourself: `bash <Vial's folder>/skills/vial-setup/scripts/backup.sh <you>/agent-vault`.

The setup status then says whether the repository is private, how many commits have not been pushed yet, and how many files are not committed and so in no backup.

**Later backups.** The backup holds only what is committed and pushed. Say yes to automatic commits and pushes in setup, or do both yourself: look at the setup status first, which says where the notes go and whether that is still private, commit as above, then `git -C ~/Documents/AgentVault push origin HEAD`. An agent's push first asks GitHub whether the repository is still private. If it is not, or if GitHub does not answer (offline, `gh` signed out), nothing is pushed: the notes stay committed on your computer and the agent tells you. The same goes for a remote on another host, where Vial cannot tell who can read it: push there yourself.

The private repository must be the Agent Vault's only remote and be called `origin`; with a second remote agents push nothing. If yours has another name (the guide for 1.0.0 called it `backup`), rename it: `git -C ~/Documents/AgentVault remote rename backup origin`. The setup status says what is wrong.

To restore, clone that private repository into a **new, empty folder**. Check that the notes and latest commit are the ones you expect. Run the setup skill, choose the restored folder as the Agent Vault and keep its Git history and preferences. If the old location is still recorded, review the permission changes before agreeing. Check the location in the final status. Start a fresh session in your project and ask where the work stands before making changes. Keep the old folder until you have verified the restore.

## 7. Updates and rollback

Pi and Codex install a specific version (a tag such as `v1.4.0`), so updating is always your choice; Claude Code installs the latest release from Vial's marketplace and updates only when you ask:

| Agent | Update to a newer version | Roll back |
|---|---|---|
| Claude Code | `claude plugin marketplace update vial` then `claude plugin update vial@vial` (third-party marketplaces do not update by themselves) | not yet verified: how Claude Code pins a marketplace to a tag is still to be checked. Until then there is no verified way back to an earlier release: reinstalling gives the latest release again. To stop using a bad release, uninstall it (section 9) |
| Codex | `codex plugin marketplace remove vial`, then add it again with the new `--ref`, then `codex plugin add vial@vial` | the same, with the earlier `--ref` |
| Pi | `pi remove git:github.com/itsavial/vial` then `pi install git:github.com/itsavial/vial@<new tag>` | the same, with the earlier tag |

Your Agent Vault and settings are untouched by updates. Codex's block in `AGENTS.md` does not depend on the version, so it needs no change. If you use `CLAUDE_CONFIG_DIR`, run the setup skill after an update from 1.3.0 or earlier and say that you want Claude Code set up: Vial now keeps its permission in that folder. An earlier version may have left one in `~/.claude/settings.json`; you can take it out there.

**Pi sessions already open.** Update between two runs, not while the agent is working. From its next run on, an open session uses the new version and shows one notice; the agent is told to read Vial's skills again. `/reload` also loads skills that the update added, and Vial's Pi extension itself. This works from the first update after the version that introduced it; a session that still runs an older version says that the installation changed and needs one `/reload`. If the new version is in another folder than the one in your Pi settings, skills are switched off in Pi, or a linked folder was switched before the session's first message, an open session may not find it: use `/reload`. Quit Pi before you move or remove Vial. Claude Code sessions keep their version until you restart them.

If Pi reports that Vial is unavailable or damaged, run `pi list` in the project. For a moved local package, check that the listed path points to the installation you intended. If `pi/vial.ts` or `core/ENTRY.md` is missing or unreadable, restore access or reinstall the trusted version using the commands above. For a project install, use `--local` (section 8). If you meant to remove Vial, finish removal (section 9) and restart Pi without it. You don't need to recreate your Agent Vault.

## 8. Only in some projects

To have Vial on only in chosen projects, install it per project instead of for your user:

- **Claude Code**: inside the project, `claude plugin install vial@vial --scope project`.
- **Pi**: inside the project, `pi install --local git:github.com/itsavial/vial@v1.4.0`.
- **Codex** has no per-project install; Vial is on in every Codex project once its block is in `~/.codex/AGENTS.md`.

A per-project install writes the project's own agent settings (`.claude/settings.json`, `.pi/settings.json`); if you commit them, everyone working on the project gets Vial too. To remove it, run inside the project `claude plugin uninstall vial@vial --scope project` or `pi remove --local git:github.com/itsavial/vial`. Per-project installs are not tested yet.

## 9. Remove

1. Run the setup skill and ask it to remove the setup (or one agent's setup). It lists the steps and does them on your yes: it takes out the Codex block and the recorded location, keeping a copy of each file, and asks about each permission entry for the Agent Vault (Codex's sandbox entry, Claude Code's permission), removing only those you added for Vial. It never touches the Agent Vault. If removal is interrupted, ask again: it lists what is still there.
2. Uninstall in each agent:

| Claude Code | Codex | Pi |
|---|---|---|
| `claude plugin uninstall vial@vial` and `claude plugin marketplace remove vial` | `codex plugin remove vial@vial` and `codex plugin marketplace remove vial` | `pi remove git:github.com/itsavial/vial` |

For a per-project install, use the commands in section 8.

Your Agent Vault, projects, other skills, logins and agents are never touched.

## 10. Where settings live, and which wins

For ordinary preferences, start with **Vial defaults**, then apply **your saved preferences**, **trusted project conventions**, and finally **your explicit choices for this task**. Later choices win when they conflict; unrelated preferences still apply. For example, a project can choose a different changelog bullet from your usual one, and you can choose a heading just for today's entry.

This order never grants permission. Platform controls, mandatory checks, consent and security rules still apply at every layer. A repository cannot authorise a push, opt you into automatic Agent Vault commits or waive a required review. Project requirements can be stricter, even when your task asks for less.

| Setting | Where | Order |
|---|---|---|
| Agent Vault location | `${XDG_CONFIG_HOME:-~/.config}/vial/agent-vault` (written during setup; the only file Vial writes for itself) | `VIAL_AGENT_VAULT` (for testing), then that file, then `~/Documents/AgentVault` if it exists |
| The command checks ([section 4](#4-use-it)) | `${XDG_CONFIG_HOME:-~/.config}/vial/command-checks`, only if you make it | `off` turns them off for both agents; anything else, or no file, leaves them on |
| Agent Vault Git choices, your reviewer, other standing preferences | `user/preferences.md` in the Agent Vault | your words in the conversation override them; a file never grants permission beyond them (ADR-0003) |
| A project's delivery requirements | `policy.md` in the project's Agent Vault folder, and the repository's own rules | they only add requirements, never remove one; two records of your own words are used: your no-CI answer, which lets Vial skip asking about CI while the host shows none that you have not answered for (ADR-0012); and a dated review profile you chose for the project, which only selects the reviewer (ADR-0003) |

To inspect the effective setup, ask the setup skill for status. It shows the Agent Vault in use, its Git choices and what is set up in each agent. It does not resolve project and task preferences. In the project, ask: “Before changing anything, compare my Agent Vault preferences, this project's instructions and policy, and my choices for this task. Tell me which settings apply, where each came from and which permissions are still needed.” Check the cited files and the current conversation.

## 11. Help

- The setup skill's status report: run the skill and ask for the status, or run `bash <Vial home>/skills/vial-setup/scripts/setup.sh status`.
- **Codex ignores Vial**: check that `~/.codex/AGENTS.md` has Vial's block and that no `~/.codex/AGENTS.override.md` exists (Codex reads that file instead).
- **The agent cannot write to the Agent Vault**: run the setup skill again; it checks Claude Code's permission and Codex's sandbox entry.
- **iCloud**: setup notes it when the Agent Vault is inside iCloud Drive, or inside Desktop or Documents while "Desktop & Documents" syncing is on. The second check is not verified on a Mac with that syncing on; if yours syncs Documents, choose a folder outside it.
- `docs/support-matrix.md`: what is tested with which versions.
