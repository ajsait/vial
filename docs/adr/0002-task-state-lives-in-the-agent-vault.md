# Canonical task state lives in the Agent Vault

Status: accepted (M1).

Each task has one Markdown record under `<agent-vault>/<project>/tasks/`. It holds only what Git and the remote cannot give back: objective, scope and acceptance criteria, spec links, repo/worktree/branch, findings, verification evidence bound to a commit, blockers and the next action. Git, PRs and CI remain the live source of truth for code and delivery state and are never copied into the record. This keeps project repositories free of Vial files, works without a Git host or credentials, and keeps durable knowledge in one store.

## Considered Options

- **Records committed in the project repo**: no lookup and shareable via PRs, but adds files to every project, can leak private reasoning publicly and splits knowledge across two stores.
- **Untracked records inside the repo's Git directory**: no lookup and no visible files, but hidden from editors, lost with the clone and still a second store. Kept as a fallback if vault lookup proves unreliable.
- **Git host issues**: breaks local-only work and couples Vial to a host.
- **The project's existing tracker**: respects team workflows but varies per project; a possible optional adapter later.
- **Harness session history or handoff notes**: ephemeral and harness-specific; cannot survive an unplanned stop.

## Consequences

- A fresh session must resolve the project from the current checkout before reading tasks, and must stop when the match is missing or ambiguous.
- A record stores the commit it was last written against, so a resuming session can detect staleness and reconcile from Git.
- Amended during M4: a delivery record may also hold the last observed check and review status, with the time and head SHA it was observed at. That snapshot exists so a fresh session knows what was waited on. It is always treated as stale and rechecked against the host before any decision.
