---
name: vial-setup
description: "Set up Vial on this machine, once: the Agent Vault (location, creation, Git choices), permission for the agents to edit it, and Vial's instructions for Codex. Also checks the setup, and removes it."
disable-model-invocation: true
---

# Vial setup

`<skill>` is this directory. Run only when the user asked for it (it is user-invoked). One machine needs it once, whichever agents use Vial. Nothing in any project repository is touched.

The script `bash <skill>/scripts/setup.sh` only reads: it reports what is set up (`status`) and lists the exact steps (`plan`). You carry the steps out with your own file tools and shell, only after the user's yes. Do exactly the listed steps, in order, and nothing else.

## Set up, or change a setting

1. Run `setup.sh status` and summarise what is already set up.
2. Ask, one question at a time, leading with the recommended answer so the user can accept it in a word. When something is already set up, the recommendation is to keep it as it is (the status shows the current value):
   - **Which agents to set up**: on a first setup, those the status shows installed. Pi needs nothing beyond the Agent Vault. Pass `--codex yes|no --claude yes|no`.
   - **Where the Agent Vault lives**: the recorded location, else `~/Documents/AgentVault`. An existing Agent Vault is adopted, never overwritten.
   - **Make it a Git repository?** Recommended yes (a history of every note, and easy backup).
   - **Should agents commit Agent Vault changes automatically?** Recommended no. Ask only if Git is yes.
   - **Should agents push those commits automatically?** Recommended no. Ask only if automatic commits are yes, the Agent Vault's only remote is its private backup, called `origin` (pushes are never forced, and a failed push never blocks work; if Gitleaks is installed, it scans them first).
3. Run `setup.sh plan` with a flag for each answer the user gave (`--vault <path> --git yes|no --autocommit yes|no --autopush yes|no --codex yes|no --claude yes|no`). Leave out the flag for any question you did not ask: the script works out the right value (for example, turning Git off also turns automatic commits off). Show the user the settings line, the notes and the numbered steps. Exit 2 means it refused: show the reasons and stop.
4. On the user's yes, do the steps in order:
   - Run each "Keep a copy first" command on its own, and edit that file only after you have seen it print `copy ok`.
   - Copy text between `BEGIN TEXT` and `END TEXT` exactly, without those two lines.
   - In every file, keep every line the step does not name.
   - A step that says "Ask the user" needs its own yes for that entry; skip it if the user says no.
   - A step that says to stop and plan again means exactly that: stop, run the `plan` command it gives (or the same one), and show the new steps. Continue only with steps the user has already approved; ask again for anything new.
   - If a step fails, stop and tell the user which step and why; do not improvise a different change.
5. Do the plan's last step: check each edited settings file is still valid, then run `setup.sh status`. Report anything not `ok`, and fix only what the plan listed.
6. Tell the user to start a new session so the agent picks up Vial, that delivery needs them signed in to their Git host (for GitHub, `gh auth login`), and that onboarding a project is next (the `vial-onboard` skill).

A later change works the same way: run `plan` with the new value (the other settings keep their current values), show it, and do the steps on the user's yes.
- **Moving the Agent Vault** keeps each preference and the Git choice. The plan's first step asks whether to move the notes; if the user says yes, do exactly what that step says (move them, record the new location), then plan again with the exact command it gives.
- **Turning Git off** turns automatic commits and pushes off and never deletes history.
- **Turning automatic commits off** turns automatic pushes off.
- **Choosing an agent no longer** (`--codex no`, `--claude no`) lists taking out its setup.

The `Agent Vault:` lines in `user/preferences.md` are what agents follow; the user may also edit them by hand.

## Remove

On the user's request, run `setup.sh plan --remove` (or `--remove --codex`, `--remove --claude` for one agent). Show the steps, and do them as in step 4 on the user's yes. The steps:
- take out the Codex block;
- delete the recorded location (full removal only);
- ask about each settings entry for the Agent Vault, one at a time, removing it only if the user added it for Vial.

The Agent Vault always stays. If a removal is interrupted, run the same plan again: it lists what is still there. To remove Vial itself, the user uninstalls the plugin or package in each agent (the setup guide lists the commands).
