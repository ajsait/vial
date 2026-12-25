# The secret scan is optional and best effort

Status: accepted on 2026-12-22 by the maintainer ("simpler optional and best effort (like the other repos)", then "i approve both of them" for the two decisions below). Supersedes secret scanning as a mandatory delivery control in ADR-0003 and ADR-0005.

The scan guard built for 1.1.0 had grown to 957 lines. It refused to commit or push without Gitleaks, and nearly every regression against 1.0.0 came from it: images, Git LFS files, submodules and accepted test credentials were refused. None of the six reference projects scans for secrets.

## Decision

- Secret scanning is no longer a mandatory delivery control. A scan that a project or its host requires still is, like any required check.
- If Gitleaks is installed, `scan-write.sh` runs it once before a commit and once before a push, with the project's own settings. A finding stops the write, and the agent asks the user about it. If the scan cannot run, the write goes ahead and the agent says that nothing was scanned. Since 2026-12-25 (maintainer), `--require-scan` stops the push instead, for a project or host that requires a scan.
- Git does the writing, with the project's own hooks. The script stays at about 150 lines: a gap that needs an unusual setup or a deliberate trick is written down, not closed.

## Considered Options

- **Keep the guard and fix each case**: rejected. Each fix added code and new edge cases.
- **No scan at all, as in the reference projects**: rejected. One Gitleaks run is cheap and catches common mistakes.

## Consequences

- Without Gitleaks, only the agent's reading of the change stands between a secret and the remote.
- With it, secrets inside binary files, archives and Git LFS content are not looked for, and an allow comment or ignore entry already in the change passes. The rule to ask the user before adding one is an instruction, not enforced by the script.
- A push scans the commits that no branch of `origin` has, as last fetched. In a fork, what upstream already published is not scanned again: it is already published there, and not this change's. If upstream is private and the push goes somewhere public, that no longer holds: scan it yourself first. The same goes for a clone whose `origin` is pointed at another repository, until `git fetch --prune origin`.
- Known and left as they are: a binary file changed while resolving a merge conflict is not named; a file name with a tab or line break can garble the list of findings; a project set to push its submodules too pushes them unscanned; and a default branch renamed during a push is not noticed.
