# The public repository holds the product only; evaluations stay private until contributors need them

Status: accepted on 2026-12-16 (maintainer decision).

Users install Vial by cloning its repository (`pi install git:…`, the Claude Code plugin marketplace), so whatever the public repository holds reaches every user's machine. Development needs the product, the evaluation engine and cases, and the tracker in one place, because most changes touch a skill, a case and the engine together. The scoring checkers, held-out material and archived runs must never be public: an evaluation whose answers can be read can be passed without the behaviour it tests.

Repositories:

| Repository | Visibility | Holds |
|---|---|---|
| `itsavial/vial-dev` | private | Development: the product, `evals/` (engine, cases, fixtures), `.scratch/`. Unchanged. |
| `itsavial/vial` | public, from v1.0.x | The product only (core, skills, scripts, hooks, adapters, their tests, docs, licence, provenance), produced from `vial-dev` by an export script at each release; no `evals/`, `.scratch/` or private material. Its README says how to contribute: run `python3 -m tests`; maintainers run the evaluations on contributors' pull requests. |
| the maintainer's private repository (not named here) | private | Scoring checkers and held-out material, the judge and its calibration, archived runs, review records, the handover, session handoffs, research notes, and `RECOVERY.md` (how the repositories link, what lives outside them and how to recreate it). Never credentials. |
| `itsavial/vial-delivery-sandbox`, `itsavial/vial-delivery-b-sandbox` | public | Disposable targets for live evaluations (synthetic content only). |

A public `vial-evals` (the engine, the development cases and their checkers, with held-out cases kept private) is deferred until contributors need to run evaluations themselves.

## Considered Options

- **Evaluations inside the public product repository**: every install would carry the fixtures and case prompts, and agents reading the installed package could find them.
- **A public `vial-evals` now, with public checkers for a development set**: lets contributors score their own changes, but running cases needs model access on the harnesses, an isolated machine and, for live cases, a GitHub sandbox with tokens, which few contributors would set up; choosing and cleaning the public checkers is substantial work; every public checker is something skills can be tuned against. Revisit when contributors ask for it.
- **Separate development repositories for product and evaluations**: every slice would become coordinated pull requests in two repositories, for no gain while one developer works on both.

## Consequences

- Each release needs an export from `vial-dev` to `itsavial/vial`: a script, built with the release check (slice 10 of evaluation coverage), that copies the reviewed product files and fails if anything private would be published.
- The question of where daily development happens after v1.0 (in `vial-dev` with exports, or in the public repository) stayed open until the release. Decided at v1.0 (19 December 2026, under the maintainer's standing instruction): development stays in `vial-dev`, and each release is a reviewed export, because the evaluations, checkers and records must stay private. Contributions to `itsavial/vial` are carried into `vial-dev` by the maintainer.
- The maintainer's private repository's published history starts at a fresh commit (2026-12-16); the earlier local history stays on the original machine only. Its pre-push hook pushes only `main`, only to that repository while it is private, and only after a secret scan.
