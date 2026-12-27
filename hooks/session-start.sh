#!/usr/bin/env bash
# Claude Code SessionStart hook (ADR-0007): prints Vial's session context, which Claude Code adds to the model's
# context at startup, resume and compaction. It also runs the task locator for the session's folder, so the model
# starts with the project's state without a permission prompt (hooks run outside tool permissions).
# Reads the hook's JSON on stdin for "cwd". Bash 3.2 or later (ADR-0008), no other runtime.
unset CDPATH
home=$(cd "${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}" && pwd -P) || exit 0
input=$(cat 2>/dev/null)
cwd=$(printf '%s' "$input" | tr '\n' ' ' | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
. "$home/hooks/vault-location.sh"
# Claude Code replaces hook output over about 10,000 characters with a 2 KB preview, which would cut ENTRY.md short
# (measured 17 December 2026: 9,679 kept, 10,459 replaced). So the locator's --show output is included only if the whole
# output stays within LIMIT bytes; otherwise its summary and the command to run, or only the command.
LIMIT=9500
locate="$home/skills/vial-task/scripts/locate.sh"
context() {   # $1: the locator's output, or empty; $2: what to do with it
  printf 'Vial home: %s\n' "$home"
  if [ -n "$vault" ] && [ -d "$vault" ]; then printf 'Agent Vault: %s\n' "$vault"
  elif [ -n "$vault" ]; then printf 'Agent Vault: missing: %s is recorded, but that folder is not there (moved or renamed, or a drive that is not connected?). Tell the user; set up a new one only if they ask for that\n' "$vault"
  else printf 'Agent Vault: not set up (the user can run the vial-setup skill)\n'; fi
  printf '\n'
  cat "$home/core/ENTRY.md"
  if [ -n "$1" ]; then
    printf '\n## Locator output for this session\n\nRun at session start from %s (exit code at the end). %s\n' "$cwd" "$2"
    printf '\n```\n%s\n```\n' "$1"
  elif [ -n "$2" ]; then
    printf '\n## Locator for this session\n\n%s\n' "$2"
  fi
}
locator() { (cd "$cwd" && bash "$locate" "$vault" "$@" 2>&1; echo "locator exit: $?"); }
fits() { [ "$(printf '%s\n' "$1" | LC_ALL=C wc -c)" -le "$LIMIT" ]; }
if [ -n "$vault" ] && [ -d "$vault" ] && [ -n "$cwd" ] && [ -d "$cwd" ]; then
  run_show="before acting, run the locator with --show yourself: \`bash $(printf '%q' "$locate") $(printf '%q' "$vault") --show\`"
  full=$(context "$(locator --show)" "Use it instead of running the locator again, unless you change checkout.")
  if ! fits "$full"; then
    full=$(context "$(locator)" "This is the summary only: the full output is too long for session context, so $run_show.")
    fits "$full" || full=$(context "" "The locator's output is too long for session context: $run_show.")
    fits "$full" || full=$(context "" "Before acting, run the locator with --show yourself, as Working says.")
  fi
  printf '%s\n' "$full"
else
  context "" ""
fi
exit 0
