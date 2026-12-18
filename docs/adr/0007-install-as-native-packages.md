# Vial installs as each agent's native package, plus one setup skill

Status: accepted on 2026-12-13 (maintainer decision). A deliberate deviation from the handover's "one idempotent installation entry point … a single guided invocation" (Section 5); supersedes M6 decisions 1 to 5 and 12 (clone and `install.sh`, launchers, linked skills, versioned copies, inventory uninstall).

Each agent installs Vial with its own package mechanism from one repository: a Claude Code plugin (with a marketplace file), a Codex plugin (with a marketplace file), and a Pi package. Vial's standing instructions arrive through a Claude Code `SessionStart` hook and a Pi extension; Codex has no reliable package mechanism for them (plugin hooks need interactive approval again after every update, and the hooks feature is off on some accounts), so a one-time `vial-setup` skill writes a short, clearly delimited pointer block into `~/.codex/AGENTS.md`. `vial-setup` is the single guided step for everything Vial-specific: the Agent Vault, its Git choices, permission to edit it, the Codex block, verification, and `remove`.

The handover wanted one entry point so that a user sees everything first, nothing is left half done, and setup is easy to explain. Native packages meet the reasons differently: each agent's installer is atomic and reversible on its own, updates and removal are the agent's own, `vial-setup` shows every change before applying it, and Vial no longer maintains a cross-agent installer (whose safety edge cases took most of the first M6 review rounds). Evidence: `.scratch/m6-installer/research-distribution.md`.

## Considered Options

- **Clone and `./install.sh` with launchers** (the first M6 build): rejected by the maintainer; a clone and separate commands to start each agent are a poor first experience, and the installer carried most of the complexity.
- **A thin `install.sh` that runs the agents' native install commands, then `vial-setup`**: honours "one entry point" but adds a script to maintain and a `curl | sh` trust step. May be added later if users ask for one command.
- **The same global instruction block for all three agents**: one mechanism everywhere, but edits two more global files and brings back Claude Code's approval prompt for the locator.

## Consequences

- Installing in three agents takes up to five native commands plus `vial-setup` once; the README shows them per agent.
- Upgrades and rollback follow the handover through pinned tags: users install a tag, upgrade by choosing the next one, and roll back by reinstalling the previous one. This was tested with local copies of the packages on Pi and Claude Code. Claude Code installs the latest release from Vial's marketplace, so pinning it to a tag and rolling it back from GitHub are not yet verified; the [setup guide](../setup-guide.md#7-updates-and-rollback) has the current instructions (note added for v1.0).
- Vial is on in every project once installed (the earlier opt-in by launcher is reversed); Claude Code and Pi also support installing for one project only.
- `vial-setup` changes files only with the user's yes and keeps a copy before each change. Its script only reads: it reports status and lists the exact steps (text and commands); the agent carries them out with its own tools and then checks the result with the script. Settings files are checked for validity afterwards. Setup keeps one file of its own, the location file; whether an agent is set up is read from the machine. Removal lists the block and the location, and asks about each settings entry for the Agent Vault rather than guessing who added it. Decided after five review rounds of earlier versions whose scripts wrote files kept finding new edge cases (contract: `.scratch/m6-installer/setup-contract.md`).
- The evaluation tooling keeps a launcher-style starter for itself under `evals/` (not shipped).
