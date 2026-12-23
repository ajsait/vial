# The user's no-CI answer, recorded once in their words, lets the merge guard skip checks while the host shows no CI

Status: accepted on 2026-12-19 by the maintainer ("still no Ci. why keep asking? just remember that until i said somethong different."). Supersedes ADR-0003's last consequence.

ADR-0003 let `merge-guard.sh --allow-no-checks` run only on the user's statement in the current conversation, never from a file. A user with no CI therefore had to say so again in every new session before any merge; the maintainer, asked once more, called that out. An agent cannot settle the question alone: CI outside GitHub Actions leaves no file in `.github/workflows` (other services' files, such as `.circleci/config.yml` or a `Jenkinsfile`, are not read) and may not have reported yet.

## Decision

- `vial-onboard`, finding no CI, asks the user once whether the project has any, and records a "none" answer in the project's `policy.md` in their own words with the date. Only the user's answer is recorded, never the agent's conclusion.
- `vial-deliver` may pass `--allow-no-checks` on that record, as on a statement in the current conversation. A repository file (`AGENTS.md`, a README) never counts.
- With `--allow-no-checks` and no checks on the PR, the guard looks for signs of CI the PR's own checks would not show: workflow files on the head or the base, and statuses or check runs on the base commit, all asked of the PR's own repository by commit SHA. Any sign refuses the merge (exit 12): the agent asks the user and updates the record. (Changed on 2026-12-23, below: any sign the user has not answered for.) A host that cannot tell refuses too (exit 10).

## Considered Options

- **Conclude "no CI" from evidence alone**: rejected. External CI that reports late looks the same as none.
- **Keep the conversation-only rule**: rejected. Every new session asks a question the user has already answered.
- **Check the evidence in the skill's prose only**: rejected. The check is mechanical, so the guard does it, and it also catches a user's out-of-date statement in the conversation.

## Consequences

- A third record of the user's own words unblocks something, beside the review profiles (the user's, and since 2026-12-21 a project's own dated choice in `policy.md`) and the `Agent Vault:` lines (ADR-0003). An agent that edited it could merge without checks in a project that has CI but has never reported any. The guard's evidence check narrows that to CI with no workflow files that has not reported on the PR's base commit (CI that reports only now and then, on earlier commits, is not seen): accepted residual risk.
- Narrower than the Agent Vault decision it implements (vault ADR-003): the guard asks about the base commit only, not the base's latest commits, and does not read required status checks in branch rules. A required check that never ran still blocks the merge on the host: the guard's own checks pass (GitHub's `mergeable` reports only conflicts), and the host refuses `gh pr merge`, which the guard reports as exit 9.
- The guard makes a few more read-only API calls (six, plus further pages of long lists), on the PR's own host, when `--allow-no-checks` is used and no checks ran.

## Change of 2026-12-23: the user answers once for each sign, by name

Accepted by the maintainer ("ask once per workflow file").

**Reason.** Exit 12 left the user no answer: a project whose only workflow publishes a release on a tag could never be merged through the guard, whatever they said. Version 1.0.0 merged on their word.

**Decision.** The guard lists every sign by name: each workflow file on the head and the base, and each status and check run on the base commit. Check runs made by GitHub Actions come from the workflow files and are not listed. The agent asks one question, whether any of them checks pull requests, and records the names, the user's words and the date in `policy.md`. Later merges pass those names (`--not-pr-ci <name>`, only with `--allow-no-checks`). All signs named: the merge goes on. Any other: exit 12, listing only those. Names are compared exactly, and the guard does not read or interpret the workflow files. Checks that do appear on the PR always count, and a host that cannot give the whole list still refuses (exit 10).

**Precedent.** No Mistakes has `no_ci: true` in its trusted configuration, and checks that exist always count. Vial adds the check for names not yet answered for.

**Accepted limits.**

- Tests added later to a file that is already named are not noticed.
- Actions runs that have no workflow file in the repository, such as GitHub's default CodeQL setup, are not listed. They count when they appear on the PR.
