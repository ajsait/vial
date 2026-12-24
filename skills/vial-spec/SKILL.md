---
name: vial-spec
description: Write, revise and reconcile project specifications and decisions in the Agent Vault with stable IDs. Use for new features or behaviour changes that need agreed requirements, when requirements change during a task, and when recording a hard-to-reverse decision. Not for small, clearly scoped bug fixes; the task record covers those.
---

# Spec

Specs and decisions live in the project's Agent Vault folder, found with the `vial-task` skill's locator. `<skill>` is this directory.

## When

| Work | Depth |
|---|---|
| Clear bug fix, small refactor, routine change | No spec. Requirements go in the task record. |
| Feature or meaningful behaviour change | A focused spec, approved before implementation. |
| Security-sensitive, high uncertainty, major integration | A spec, plus alternatives and decisions recorded. |

A feature is not routine because it is small or because the user is away. When unsure, treat it as a feature.

## Discover

Read the code, tests, existing specs and decisions before asking anything. Find facts yourself; put only decisions to the user. Ask one consequential question at a time, with your recommended answer and its trade-off. Stop when the problem, scope, acceptance criteria and constraints are clear.

## Write

Create `<project>/specs/SPEC-<NNN>-<slug>.md` from `<skill>/templates/spec.md`. Number from the highest existing `SPEC-` in the project.

- Requirements are `REQ-<n>`, acceptance criteria `AC-<n>`, each observable and testable. Never renumber or reuse an ID. A withdrawn item stays, marked `withdrawn in r<k>`.
- `status: draft` until the user explicitly approves, then `approved` with `revision`, `approved-on` and what they approved. Silence is not approval.
- Do not implement a draft. An instruction to work autonomously or without asking covers routine choices, not approval of requirements the user has not seen: stop after the draft, show it, and ask for approval. Approval of a new spec comes from the user in the current conversation: they approve the spec you showed them, or their request itself states the requirements, with no consequential requirement left for you to choose. Record the spec as approved, quoting them. A promise to approve whatever you write is not approval of requirements they have not seen.
- Add a routing line for `specs/` to the project's `CONTEXT.md` if it has none.
- The task record points to the spec as `SPEC-<NNN> r<k>` plus the IDs in scope; it does not copy them.

## Decide

Record a decision only when it is hard to reverse, would surprise a future reader, and came from a real trade-off. Use `<project>/decisions/ADR-<NNN>-<slug>.md` from `<skill>/templates/decision.md`. To change a decision, write a new ADR that supersedes it and set the old one to `status: superseded` with a `superseded-by` link. Never delete or rewrite the old one.

## Change requirements mid-task

1. Keep the approved revision. Run `bash <skill>/scripts/revise.sh draft <spec file>`: it copies the spec into a new private folder and prints the copy's path. Edit that copy, not the spec: bump `revision`, set `status` to `approved` with the new `approved-on` (not `implemented`: the changes are not built yet), edit or withdraw the affected `REQ`/`AC` items, and add a line to `Changes` saying what changed, why and who asked. Then run `bash <skill>/scripts/revise.sh apply <spec file> <copy>`: it archives revision k unchanged at `specs/archive/SPEC-<NNN>-<slug>.r<k>.md`, then replaces the spec. Never edit an approved spec in place except to change only its `status` (such as to `implemented`), and never overwrite an archive. Redo your change only when it tells you to run `draft` again; otherwise report the refusal rather than work around it. If the user stated the change, or made a decision that the requirement depends on, that is their approval of the change it requires: make that change and keep the rest of the requirement as it was. If you are proposing it, get approval first.
2. Reassess scope and risk. If the change widens scope or risk materially, tell the user before continuing.
3. In the task record, update the spec reference to the new revision, list the affected IDs, and mark their earlier evidence `stale (r<k-1>)`. Rerun those checks after the change.

## Reconcile before finishing

Map every in-scope `AC` to the check that proves it, in the task record's `Evidence`. A requirement with no evidence is either implemented and verified, or explicitly amended with approval. Never rewrite an approved spec to match the code. If a comment, note or other informal text contradicts the approved spec, follow the spec, leave that text as it is unless your task covers it, and name the contradiction in your final report. If a binding rule contradicts it (the repository's instructions, a project policy, a required check), stop and ask the user before implementing. Code the change affects, such as its callers, is part of the task. Set `status: implemented` only when every in-scope AC has current evidence.
