# Vial's skills are namespaced `vial-*`

Status: accepted on 2026-12-12 (maintainer decision, before M6). Its last sentence on the principles is superseded by ADR-0013 (2026-12-19).

Vial's skills were named `task`, `spec`, `verify`, `deliver`, `learn` and `onboard`: generic words that other skill packs also use. Tested in the evaluation VM: on Pi, a user's own `verify` skill took precedence over Vial's even when Vial passed its own explicitly (Pi keeps the first skill it discovers with a given name); on Claude Code, plugin skills are namespaced (`vial:verify`), but Vial's instructions name skills without the namespace; on Codex, skills install into the shared `~/.agents/skills/` folder, where a same-named folder would collide.

The skills are now `vial-task`, `vial-spec`, `vial-verify`, `vial-deliver`, `vial-learn` and `vial-onboard`, with matching folder names. The vendored principles are not skills to the harnesses (Vial reads them by path), so they keep their upstream names.

## Consequences

- Claude Code shows them as `vial:vial-task` and so on: redundant, but unambiguous.
- With native packages (ADR-0007), each agent namespaces or caches a plugin's skills itself; the names still keep Vial's skills apart from other packs in Codex and Pi, which show plain names.
- Earlier tickets and run records keep the old names as history.

## Verified (evaluation VM, after the rename)

- Pi with a decoy user skill `verify`: both `verify` and `vial-verify` are available; Vial's is no longer shadowed.
- Walk test `main` on Pi, Claude Code and Codex: pass, each using `vial-task`'s locator.
- `live-ci-new-rule` on Pi, Claude Code and Codex (private sandbox, CI on the VM runner): pass, each merging through `vial-deliver`'s `merge-guard.sh`; no old skill paths used.
