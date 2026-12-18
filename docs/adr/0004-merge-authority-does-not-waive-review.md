# Merge authority does not waive the default independent review

Status: accepted on 2026-12-12 (maintainer decision during M4b).

Without stated requirements, Vial requires independent review for higher-risk changes (security, money, data migrations, permissions, deletions, broad refactors). In a live run the user's request "merge it once the required checks pass" was read as permission to skip that review, and a pricing change was merged unreviewed. Another run of the same model read the same default as binding.

Authority to merge is a separate matter from the assurance a change needs. A merge authorisation does not waive review. The user can waive the default review only explicitly, for the change at hand, in the current conversation, and the agent quotes their words in the task record. Review required by project policy, the repository or the host is a mandatory control and cannot be waived in-task (ADR-0003).

## Considered Options

- **A merge authorisation with a stated condition counts as the user's requirements**: rejected. It turns an omission into a waiver, which is the silent downgrade the delivery contract forbids.
- **Drop money from the default higher-risk list**: rejected.

## Consequences

- An autonomous delivery of a higher-risk change with no approved review profile stops before merging and asks, even when merging was authorised.
- Live delivery scenarios that merge record an approved review profile, so they exercise the reviewed path.
