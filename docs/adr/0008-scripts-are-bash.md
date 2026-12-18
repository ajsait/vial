# Vial's scripts are bash, compatible with bash 3.2

Status: accepted on 2026-12-13 (maintainer decision). A deliberate deviation from the handover's "POSIX sh plus Markdown" runtime rule. Narrowed by ADR-0009 (2026-12-14): development tooling, including the evaluation tooling and the repository tests, is Python.

Vial's scripts (the locator, onboarding, run-at, the merge guard, setup, the Claude Code session hook, and the evaluation tooling) were written to POSIX `sh`, so they ran unchanged under any `/bin/sh` (bash on macOS, dash on Debian and Ubuntu). Strict POSIX `sh` lacks arrays, `[[ ]]`, string functions and process substitution, which made the scripts harder to write and read. Other skill packs that script use bash (Superpowers, Matt Pocock's skills) or Node and Python (Pstack, Anthropic's skills).

The scripts now use `#!/usr/bin/env bash` and are called as `bash <script>`. They must run on bash 3.2, the version macOS ships and will not update: no associative arrays, no `${var,,}` or `${var^^}`, no `mapfile`/`readarray`, no `|&`, no `;;&`, no negative array indexes. Shellcheck checks them as bash.

## Considered Options

- **Keep POSIX `sh`**: the most portable, but the clunkiest to maintain.
- **Bash 4 or later**: nicer features, but macOS users would have to install a newer bash, a runtime dependency the handover rules out.
- **Node or Python**: a real runtime dependency; rejected.

## Consequences

- Bash is present on macOS, mainstream Linux and WSL; a minimal system without bash (some containers) needs it installed. The support matrix states bash 3.2 or later.
- Existing code stays valid (POSIX `sh` runs under bash); it is simplified with bash features as files are touched, never beyond 3.2.
- Generated test stubs and `sh -c` snippets may stay `sh`; they are not Vial's shipped code.
