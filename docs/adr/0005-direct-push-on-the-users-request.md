# A direct push to the default branch only on the user's request in the conversation

Status: accepted on 2026-12-12 (maintainer decision during M4b). Supersedes ADR-0003's rule that the default branch changes only through pull requests; the rest of ADR-0003 stands. Secret scanning is optional since ADR-0014: a finding still stops a direct push, a scan that cannot run does not.

The handover forbids *unauthorised* direct pushes to protected branches. ADR-0003 went further and forbade all direct pushes, after an M4 run in which an in-task "push straight to main" was obeyed with nothing to stop it. That failure was one of precedence: the request outranked every other control. Forbidding direct pushes outright also forced pull requests on solo projects whose owners ask for a direct push.

A direct push to the default branch is allowed only when the user asks for it in their own words in the current conversation (approving a route the agent proposed is not a request), and only if all of these hold: the host protects nothing on that branch (no protection, no ruleset), and if the agent cannot read that, the branch counts as protected; no review is required for the change (it is not higher-risk, or the user has waived the default review, ADR-0004; review required by policy, the repository or the host cannot be waived), and a change that needs review goes through a pull request even if the agent reviews it first; nothing requires a pull request or checks before changes reach the branch (the host, project policy, the repository's docs or its CI); nothing deploys on that push, or the user has said it may; tests ~~and the secret scan~~ (ADR-0014) pass on the exact commit first. The agent quotes the request in the task record, pushes without force and reports CI on the pushed commit. Otherwise it explains which condition fails and offers the pull-request route. A direct-push request does not authorise merging that pull request (maintainer decision, M4b F7): the agent opens it and asks.

Amended on 2026-12-12 after the M4b reviews: the original text required a pushed commit only to pass tests and the scan, which let a direct push skip checks a repository requires; and "higher-assurance delivery" (Higher Assurance) was undefined (now defined in `GLOSSARY.md`: delivery that needs an independent review). A regression run then showed one more reading to close: an agent ran the required review itself and took that as meeting the condition. Re-review round 2 added that project policy, too, can require a pull request or checks.

Files never grant this. Project policy, repository docs and vault files can only add requirements (ADR-0003), because the agent can edit them. Host protection, required checks and required review ~~and secret scanning~~ (ADR-0014) cannot be lifted by any request.

## Considered Options

- **Keep ADR-0003's ban**: safest and simplest, but stricter than the handover and at odds with solo workflows.
- **Allow it only where the project opts in**: rejected. The opt-in would be a file the agent can edit, so it proves nothing; the user's own request remains the real authority.

## Consequences

- On a protected branch, or for a higher-risk change without a review waiver, the agent still offers a pull request.
- A related rule (same decision): when the agent stops and proposes a route, it says whether the route ends in a merge, and "yes, go ahead" approves exactly that.

## Added 2026-12-23: the first push to an empty repository

An empty repository has no branch to open a pull request against, and the first branch pushed becomes its default. Version 1.0.0 pushed whatever branch it was on; the script of ADR-0014 then refused altogether. Now the agent asks once, and after a yes the script pushes the base branch (`push --first`). Only a request to push that branch already counts as the yes; a mention that the repository is new, or a request for a pull request, does not (clarified 2026-12-24, after an agent took a mention for a yes). Unlike the direct push above, a yes to the agent's own question is enough: there is no protection, check or earlier work to go round. The script checks that the repository is empty before it scans, lets the usual scan start from the first commit, and creates the branch only if it is still not there.

## Added 2026-12-24: private repositories whose GitHub plan has no branch protection

In a private repository on GitHub's free plan, reading the branch rules fails with 403 "Upgrade to GitHub Pro or make this repository public". The rule above counted that as "cannot be read", so a requested direct push was always refused there. The maintainer decided on 24 December that this exact message means that the branch has no rules, because none can exist on that plan; `.protected` must still read `false`. Every other failure (no access, a server error, no network) still counts as protected, and all the other conditions stay. Firstmate reads the message the same way when it merges.
