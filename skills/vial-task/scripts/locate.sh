#!/usr/bin/env bash
# Resolve the Agent Vault project for a Git checkout and list its open Task Records.
#
# Usage: locate.sh <agent-vault> [--show | --check-lesson <lesson-path>] [checkout-dir]
# --check-lesson prints only the matching lesson line. Use the exact path the locator lists.
#
# Output on success (exit 0):
#   project: <agent-vault>/<project-id>
#   scope: never list or search the vault root or other projects' folders ... (a fixed reminder, read before any other vault command)
#   open: <task-record-path> | status: <status> | branch: <branch> | <title>
#   lesson: <lesson-path> | <applies-when>      (project and shared lessons with status: active)
#   proposal: <path> | status: <status> | updated: <date> | <title>   (--show only: open Vial proposals, if any)
# Symbolic links inside the vault are never followed or read.
# With --show, also prints the project's CONTEXT.md and policy.md (delivery requirements, if present) and, when exactly one record
# is open, that record and the specs and decisions it refers to (SPEC-<NNN> and
# ADR-<NNN> IDs, and relative links into the project's specs/ or decisions/, never
# archived revisions), plus the user's preferences under the order of ordinary choices, so a resuming agent needs no
# further vault reads to start.
#
# Exit codes:
#   0 exactly one project matched
#   1 usage error or unreadable vault
#   2 not onboarded: no active project declares this checkout. Offboarded projects never match. A project whose
#     recorded path no longer holds it (gone, or another repository) is listed as "moved?" when it could be this
#     checkout (no first commit recorded, or this history has it), for onboard.sh --rebind. A project that records
#     this path but whose first commit (repo-root) is not in this checkout is listed as "identity-mismatch".
#   3 not inside a Git checkout
#   4 ambiguous: more than one project declares this checkout
#   5 unconfirmed: the one project for this path has no recorded first commit, and this is not the checkout the user
#     confirmed for it; nothing of the project is shown until the user confirms (onboard.sh --confirm-identity <id>)
#   6 requested lesson not discoverable with a nonblank trigger
set -u
unset CDPATH

vault=${1:-}
show=0
target=''
case ${2:-} in
  --show) show=1; shift ;;
  --check-lesson)
    if [ -z "${3:-}" ] || [ "$#" -gt 4 ]; then
      echo 'usage: locate.sh <agent-vault> --check-lesson <lesson-path> [checkout-dir]' >&2
      exit 1
    fi
    target=$3; shift 2 ;;
esac
dir=${2:-$PWD}

while [ "${vault%/}" != "$vault" ] && [ "$vault" != "/" ]; do vault=${vault%/}; done
if [ -z "$vault" ] || [ ! -d "$vault" ]; then
  echo "error: Agent Vault not found: ${vault:-<unset>}" >&2
  exit 1
fi

common=$(git -C "$dir" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || {
  echo "error: not a Git checkout: $dir" >&2
  exit 3
}
common=$(cd "$common" && pwd -P)

# Print a front-matter field from a Markdown file (first block between --- lines); nothing unless the block is closed.
field() {
  key="$2" awk 'BEGIN { key = ENVIRON["key"] }
    NR == 1 && $0 != "---" { exit }
    NR > 1 && $0 == "---" { if (found) print v; exit }
    NR > 1 && !found {
      i = index($0, ":")
      if (i > 0 && substr($0, 1, i - 1) == key) {
        v = substr($0, i + 1); sub(/^[ \t]+/, "", v); sub(/[ \t\r]+$/, "", v); found = 1
      }
    }' "$1"
}

matches=''
moved=''
mismatch=''
count=0
# This checkout's first commit(s): none for an empty repository or a shallow clone (its boundary is not a first commit).
shallow=$(git -C "$dir" rev-parse --is-shallow-repository 2>/dev/null || echo false)
roots=''; [ "$shallow" = true ] || roots=$(git -C "$dir" rev-list --max-parents=0 HEAD 2>/dev/null || true)
gone_or_other() { # gone_or_other <recorded repo> <recorded root>: the recorded path no longer holds that project
  [ -e "$1" ] || return 0
  [ -n "$2" ] || return 1
  ! git -C "$1" rev-list --max-parents=0 HEAD 2>/dev/null | grep -q -x -F "$2"
}
# A regular file inside the vault, reached without passing through any symbolic link.
plain() {
  [ -f "$1" ] || return 1
  p=$1
  while [ "$p" != "$vault" ] && [ "$p" != "/" ] && [ "$p" != "." ]; do
    [ ! -L "$p" ] || return 1
    p=$(dirname "$p")
  done
}

for ctx in "$vault"/*/CONTEXT.md; do
  plain "$ctx" || continue
  repo=$(field "$ctx" repo)
  [ -n "$repo" ] || continue
  case $repo in /*) ;; *) continue ;; esac   # registrations record an absolute repository path
  # A moved project is suggested only if it could be this checkout: no first commit recorded, or this history has it.
  hint_ok=yes; want=$(field "$ctx" repo-root)
  if [ -n "$want" ] && [ -n "$roots" ] && ! printf '%s\n' "$roots" | grep -q -x -F "$want"; then hint_ok=no; fi
  if [ -n "$want" ] && [ "$shallow" = true ]; then hint_ok=no; fi   # a shallow clone cannot show the first commit: fetch --unshallow first
  if [ "$(field "$ctx" status)" = offboarded ]; then
    [ "$hint_ok" = no ] || ! gone_or_other "$repo" "$want" || moved="$moved  moved?: $(dirname "$ctx") (offboarded; its recorded repository $repo no longer holds it)
"
    continue
  fi
  [ "$repo" = "$common" ] || [ "$hint_ok" = no ] || ! gone_or_other "$repo" "$want" || moved="$moved  moved?: $(dirname "$ctx") (its recorded repository $repo no longer holds it)
"
  [ -d "$repo" ] && repo=$(cd "$repo" && pwd -P)
  if [ "$repo" = "$common" ]; then
    want=$(field "$ctx" repo-root)
    # Fail closed: a recorded first commit must be found (an empty repository, or a shallow clone, cannot show it).
    if [ -n "$want" ] && ! printf '%s\n' "$roots" | grep -q -x -F "$want"; then
      why="a different repository"; [ "$shallow" != true ] || why="or a shallow clone: git fetch --unshallow, then retry"
      mismatch="$mismatch  identity-mismatch: $(dirname "$ctx") records this path, but its first commit $want is not in this checkout ($why)
"
      continue
    fi
    count=$((count + 1))
    project=$(dirname "$ctx")
    matches="$matches  $project
"
  fi
done

if [ "$count" -eq 0 ]; then
  echo "not-onboarded: no project in $vault declares repo: $common" >&2
  if [ "$shallow" = true ]; then echo "  note: this is a shallow clone; a moved project is recognised only after git fetch --unshallow" >&2; fi
  [ -z "$mismatch" ] || printf '%s' "$mismatch" >&2
  [ -z "$moved" ] || printf '%s' "$moved" >&2
  exit 2
fi
if [ "$count" -gt 1 ]; then
  echo "ambiguous: several projects declare repo: $common" >&2
  printf '%s' "$matches" >&2
  exit 4
fi

# A project registered without its first commit (onboarded before any commit, or from a shallow clone) is never matched
# by path alone (fail closed, ADR-0001): only the exact checkout the user confirmed (its .git folder on disk, recorded as
# confirmed-checkout) matches. Any other checkout at that path: name the project, show nothing of it, and stop.
pending=''
if [ -z "$(field "$project/CONTEXT.md" repo-root)" ]; then
  # shellcheck disable=SC2012  # one known path; ls -i is the portable way to read its inode
  here_id=$(ls -di "$common" 2>/dev/null | awk '{print $1}')
  if [ -z "$here_id" ] || [ "$(field "$project/CONTEXT.md" confirmed-checkout)" != "$here_id" ]; then
    echo "unconfirmed: $project records this path but its identity cannot be checked; ask the user whether this checkout is that project. With their yes: onboard.sh <vault> --confirm-identity $(basename "$project")" >&2
    exit 5
  fi
  [ -z "$roots" ] || pending=yes   # the confirmed checkout now has a first commit to record
fi
# Check membership in the same listing a fresh session uses. Never open a caller-supplied path.
lessons() {
  local lesson trigger
  for lesson in "$project"/lessons/*.md "$vault"/shared/lessons/*.md; do
    [ -z "$target" ] || [ "$lesson" = "$target" ] || continue
    plain "$lesson" || continue
    [ "$(field "$lesson" status)" = active ] || continue
    trigger=$(field "$lesson" applies-when)
    if [ -n "$target" ] && [[ ! $trigger =~ [^[:space:]] ]]; then continue; fi
    printf 'lesson: %s | %s\n' "$lesson" "$trigger"
    if [ -n "$target" ]; then return 0; fi
  done
  [ -z "$target" ]
}
if [ -n "$target" ]; then
  if lessons; then exit 0; fi
  echo 'lesson not discoverable: check its path, active status and applies-when' >&2
  exit 6
fi
echo "project: $project"
echo "scope: never list or search the vault root or other projects' folders unless the user asks; open other vault files only by the exact paths Vial gives"
if [ -n "$pending" ]; then
  echo "identity: record this project's first commit now (same confirmed checkout; no question needed): onboard.sh <vault> --confirm-identity $(basename "$project")"
fi
# The specs and decisions a record refers to, once each: SPEC-<NNN> and ADR-<NNN> IDs (the vial-spec file names) and
# relative links that resolve into this project's specs/ or decisions/ folder. Never archived revisions, nothing
# outside the project, never through a symbolic link.
linked() {
  rec_dir=$(dirname "$1")
  canon=$(cd "$project" && pwd -P)
  {
    grep -o -E '(SPEC|ADR)-[0-9]+' "$1" | while IFS= read -r id; do
      case $id in SPEC-*) sub=specs ;; *) sub=decisions ;; esac
      for doc in "$project/$sub/$id"-*.md; do printf '%s\n' "$doc"; done
    done
    grep -o -E '[^][()`<>"'"'"' ]+\.md' "$1" | while IFS= read -r rel; do
      case $rel in /*) continue ;; esac
      d=$(cd "$rec_dir" 2>/dev/null && cd "$(dirname "$rel")" 2>/dev/null && pwd -P) || continue
      case $d in "$canon/specs" | "$canon/decisions") printf '%s\n' "$project/${d##*/}/${rel##*/}" ;; esac
    done
  } | awk '!seen[$0]++' | while IFS= read -r doc; do
    case $doc in "$project"/specs/* | "$project"/decisions/*) plain "$doc" && printf '%s\n' "$doc" ;; esac
  done
}

open_count=0
open_last=''
for rec in "$project"/tasks/*.md; do
  plain "$rec" || continue
  status=$(field "$rec" status)
  case "$status" in
    done|cancelled) continue ;;
  esac
  title=$(awk '/^# /{sub(/^# /, ""); print; exit}' "$rec")
  echo "open: $rec | status: ${status:-unknown} | branch: $(field "$rec" branch) | $title"
  open_count=$((open_count + 1))
  open_last=$rec
done
lessons
if [ "$show" -eq 1 ]; then
  # Open proposals to change Vial itself (proposed, approved, adopted in part, or older free text not yet migrated),
  # one line each, at most 20 (then a count); nothing when all are closed.
  shown=0 more=0
  for prop in "$vault"/proposals/*.md; do
    plain "$prop" || continue
    line=$(awk -v path="$prop" '
      NR == 1 && $0 != "---" { exit }
      NR > 1 && !fm_done && $0 == "---" { fm_done = 1; next }
      !fm_done && /^status:/ { s = $0; sub(/^status:[ \t]*/, "", s); sub(/[ \t\r]+$/, "", s) }
      !fm_done && /^updated:/ { u = $0; sub(/^updated:[ \t]*/, "", u) }
      fm_done && /^# / { t = substr($0, 3); exit }
      END {
        closed = s ~ /^(adopted|declined|superseded)([ (;:]|$)/ && s !~ /^adopted in part/
        if (!fm_done || (closed && u != "")) exit
        if (length(t) > 100) t = substr(t, 1, 97) "..."
        if (length(s) > 60) s = substr(s, 1, 57) "..."
        printf "proposal: %s | status: %s | updated: %s | %s\n", path, (s != "" ? s : "unknown"), (u != "" ? u : "-"), t
      }' "$prop")
    [ -n "$line" ] || continue
    if [ "$shown" -lt 20 ]; then echo "$line"; shown=$((shown + 1)); else more=$((more + 1)); fi
  done
  [ "$more" -eq 0 ] || echo "proposals: $more more open in $vault/proposals"
  if plain "$vault/user/preferences.md"; then
    printf '\nOrdinary choices (formatting, naming): this request > trusted project conventions > these saved preferences > Vial defaults; none of them grants permission, except the saved `Agent Vault:` lines below, which set Agent Vault commits and pushes.\n'
    printf '===== %s\n' "$vault/user/preferences.md"
    cat "$vault/user/preferences.md"
  fi
  printf '\n===== %s\n' "$project/CONTEXT.md"
  cat "$project/CONTEXT.md"
  if plain "$project/policy.md"; then
    printf '\n===== %s\n' "$project/policy.md"
    cat "$project/policy.md"
  fi
  if [ "$open_count" -eq 1 ]; then
    printf '\n===== %s\n' "$open_last"
    cat "$open_last"
    linked "$open_last" | while IFS= read -r doc; do
      printf '\n===== %s\n' "$doc"
      cat "$doc"
    done
  fi
fi
exit 0
